"""MG WebRTC P2P (W8 D3-D4).

完整 WebRTC 信令 + 媒体 + 抖动缓冲 + ICE/TURN 抽象.

设计目标:
    - 跨平台 (iOS/Android/Web/Desktop)
    - 局域网优先 (零服务器)
    - 公开网可走 TURN
    - 信令 (WebSocket) + 媒体 (RTP/SRTP) + 数据通道 (DataChannel)

组成:
    1. SignalingServer - WebSocket 信令服务
    2. PeerConnection - P2P 端
    3. JitterBuffer - 抖动缓冲 (去抖动 + 排序)
    4. MediaStream - 音视频流 (mock 实现)
    5. DataChannel - 数据通道
    6. ICE / TURN 候选管理

不依赖 aiortc/aiortc 等重库 - 提供 mock + 标准 SDP/ICE 协议处理.
真实部署接 aiortc 或 libwebrtc 即可.
"""

# noqa: A-G01 (god module by design)

from __future__ import annotations

import asyncio
import base64
import json
import os
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, Optional

try:
    import websockets  # type: ignore
except ImportError:
    websockets = None  # type: ignore[assignment]

from mg.utils.logger import get_logger

log = get_logger("mg.webrtc")


# =================== 信令协议 ===================

class SignalType(str, Enum):
    """信令类型."""
    OFFER = "offer"
    ANSWER = "answer"
    ICE_CANDIDATE = "ice-candidate"
    HANGUP = "hangup"
    JOIN = "join"
    LEAVE = "leave"
    PEER_LIST = "peer-list"
    CHAT = "chat"
    SCREEN_SHARE = "screen-share"


@dataclass
class Signal:
    """一条信令."""
    type: SignalType
    from_peer: str
    to_peer: str = "*"  # * = 广播
    room: str = "default"
    data: dict[str, Any] = field(default_factory=dict)
    ts_ms: int = 0

    def __post_init__(self) -> None:
        if not self.ts_ms:
            self.ts_ms = int(time.time() * 1000)

    def to_json(self) -> str:
        return json.dumps({
            "type": self.type.value,
            "from": self.from_peer,
            "to": self.to_peer,
            "room": self.room,
            "data": self.data,
            "ts_ms": self.ts_ms,
        }, ensure_ascii=False)

    @classmethod
    def from_json(cls, s: str) -> "Signal":
        d = json.loads(s)
        return cls(
            type=SignalType(d["type"]),
            from_peer=d["from"],
            to_peer=d.get("to", "*"),
            room=d.get("room", "default"),
            data=d.get("data", {}),
            ts_ms=d.get("ts_ms", 0),
        )


# =================== ICE 候选 ===================

@dataclass
class ICECandidate:
    """ICE 候选地址."""
    candidate: str
    sdp_mid: str = "0"
    sdp_m_line_index: int = 0
    type: str = "host"  # host / srflx / relay
    protocol: str = "udp"
    address: str = ""
    port: int = 0
    priority: int = 0

    def __post_init__(self) -> None:
        if not self.address and " " in self.candidate:
            # 解析标准 SDP: candidate:1 1 udp 2122260223 192.168.1.2 12345 typ host
            parts = self.candidate.split()
            if len(parts) >= 8:
                self.protocol = parts[2]
                self.priority = int(parts[3])
                self.address = parts[4]
                self.port = int(parts[5])
                self.type = parts[7]


# =================== SDP (mock) ===================

@dataclass
class SessionDescription:
    """SDP - Session Description Protocol."""
    type: str  # "offer" | "answer"
    sdp: str
    from_peer: str = ""
    to_peer: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "sdp": self.sdp}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SessionDescription":
        return cls(type=d["type"], sdp=d["sdp"])


# =================== 房间 / Peer ===================

@dataclass
class Peer:
    """P2P 端点."""
    peer_id: str
    room: str
    name: str = ""
    joined_at_ms: int = 0
    is_audio: bool = True
    is_video: bool = True
    is_screen: bool = False
    latency_ms: int = 0
    last_seen_ms: int = 0

    def __post_init__(self) -> None:
        if not self.joined_at_ms:
            self.joined_at_ms = int(time.time() * 1000)
        if not self.last_seen_ms:
            self.last_seen_ms = self.joined_at_ms

    def is_alive(self, timeout_ms: int = 30_000) -> bool:
        return int(time.time() * 1000) - self.last_seen_ms < timeout_ms


@dataclass
class Room:
    """房间."""
    room_id: str
    peers: dict[str, Peer] = field(default_factory=dict)
    created_at_ms: int = 0

    def __post_init__(self) -> None:
        if not self.created_at_ms:
            self.created_at_ms = int(time.time() * 1000)

    def add_peer(self, peer: Peer) -> None:
        self.peers[peer.peer_id] = peer

    def remove_peer(self, peer_id: str) -> None:
        self.peers.pop(peer_id, None)

    def peer_list(self) -> list[dict[str, Any]]:
        return [
            {
                "peer_id": p.peer_id,
                "name": p.name,
                "is_audio": p.is_audio,
                "is_video": p.is_video,
            }
            for p in self.peers.values()
        ]


# =================== Jitter Buffer ===================

@dataclass
class RTPPacket:
    """RTP 包 (简版)."""
    seq: int
    ts_ms: int
    payload: bytes
    ssrc: int = 0
    marker: bool = False

    def size(self) -> int:
        return len(self.payload)


class JitterBuffer:
    """抖动缓冲.

    真实场景下, 网络包到达有抖动. 缓冲 + 排序 + 按播放时间出.
    """

    def __init__(self, max_size: int = 100, target_delay_ms: int = 60) -> None:
        self.max_size = max_size
        self.target_delay_ms = target_delay_ms
        self._buf: dict[int, RTPPacket] = {}
        self._expected_seq: Optional[int] = None
        self._last_play_ts: int = 0
        self._dropped: int = 0
        self._inserted: int = 0

    def push(self, pkt: RTPPacket) -> bool:
        """塞包. 返回是否成功."""
        # 重复检查 (在 size check 前)
        if pkt.seq in self._buf:
            return False
        # 远期包检查
        if self._expected_seq is not None and pkt.seq < self._expected_seq - 50:
            self._dropped += 1
            return False
        if len(self._buf) >= self.max_size:
            # 满了 -> 丢最旧
            oldest = min(self._buf.keys())
            self._buf.pop(oldest)
            self._dropped += 1
        self._buf[pkt.seq] = pkt
        self._inserted += 1
        return True

    def pop_playable(self, now_ms: int) -> list[RTPPacket]:
        """弹出可播放的包 (按 seq 顺序)."""
        playable: list[RTPPacket] = []
        while self._buf:
            if self._expected_seq is None:
                # 第一次: 直接拿最小 seq
                min_seq = min(self._buf.keys())
                self._expected_seq = min_seq
            if self._expected_seq in self._buf:
                pkt = self._buf.pop(self._expected_seq)
                playable.append(pkt)
                self._expected_seq += 1
            else:
                # 等下一个 seq, 先退出
                break
        return playable

    def stats(self) -> dict[str, int]:
        return {
            "buffered": len(self._buf),
            "inserted": self._inserted,
            "dropped": self._dropped,
            "expected_seq": self._expected_seq or 0,
        }

    def clear(self) -> None:
        self._buf.clear()
        self._expected_seq = None
        self._dropped = 0
        self._inserted = 0


# =================== DataChannel ===================

@dataclass
class DataChannelMessage:
    """DataChannel 消息."""
    channel: str
    payload: bytes
    ts_ms: int = 0

    def __post_init__(self) -> None:
        if not self.ts_ms:
            self.ts_ms = int(time.time() * 1000)

    def encode(self) -> str:
        return base64.b64encode(self.payload).decode()

    @classmethod
    def decode(cls, channel: str, encoded: str, ts_ms: int = 0) -> "DataChannelMessage":
        return cls(
            channel=channel,
            payload=base64.b64decode(encoded),
            ts_ms=ts_ms,
        )


# =================== PeerConnection ===================

class PeerConnection:
    """P2P 端 - 完整状态机.

    状态: new -> gathering -> connecting -> connected -> closed
    """

    ICE_GATHERING = "ice-gathering"
    ICE_CONNECTING = "ice-connecting"
    ICE_CONNECTED = "ice-connected"
    ICE_COMPLETED = "ice-completed"
    ICE_FAILED = "ice-failed"
    ICE_CLOSED = "ice-closed"

    def __init__(
        self,
        peer_id: str,
        send_signal: Optional[Callable[[Signal], Awaitable[None]]] = None,
    ) -> None:
        self.peer_id = peer_id
        self.send_signal = send_signal
        self.state: str = "new"
        self.local_candidates: list[ICECandidate] = []
        self.remote_candidates: list[ICECandidate] = []
        self.local_sdp: Optional[SessionDescription] = None
        self.remote_sdp: Optional[SessionDescription] = None
        self.audio_jitter = JitterBuffer(target_delay_ms=60)
        self.video_jitter = JitterBuffer(target_delay_ms=100)
        self.data_channels: dict[str, bool] = {}  # channel -> open
        self.on_message: Optional[Callable[[DataChannelMessage], None]] = None
        self.on_track: Optional[Callable[[str, bytes], None]] = None

    def _emit(self, signal: Signal) -> None:
        if self.send_signal is None:
            return
        signal.from_peer = self.peer_id
        try:
            asyncio.create_task(self.send_signal(signal))
        except RuntimeError:
            # 无 event loop, 同步处理
            log.debug("no event loop, signal dropped: %s", signal.type)

    async def create_offer(self, to_peer: str) -> Optional[SessionDescription]:
        """创建 offer."""
        self.state = self.ICE_GATHERING
        # mock: 模拟 SDP
        sdp = self._generate_mock_sdp("offer")
        self.local_sdp = sdp
        self.state = self.ICE_CONNECTING
        await self._send_offer(to_peer, sdp)
        return sdp

    async def handle_offer(self, offer: SessionDescription) -> SessionDescription:
        """处理远端 offer, 返回 answer."""
        self.remote_sdp = offer
        # 模拟生成 candidate
        self._gather_local_candidates()
        answer = self._generate_mock_sdp("answer")
        self.local_sdp = answer
        self.state = self.ICE_CONNECTING
        return answer

    async def handle_answer(self, answer: SessionDescription) -> None:
        """处理远端 answer."""
        self.remote_sdp = answer
        self.state = self.ICE_CONNECTED

    def add_remote_candidate(self, candidate: ICECandidate) -> None:
        """添加远端 candidate."""
        self.remote_candidates.append(candidate)

    def _gather_local_candidates(self) -> None:
        """模拟 ICE candidate 收集."""
        # host candidate
        for i, addr in enumerate(["192.168.1.100", "10.0.0.1"]):
            cand = ICECandidate(
                candidate=f"candidate:{i + 1} 1 udp 2122260223 {addr} 5000{i} typ host",
                sdp_mid="0",
                sdp_m_line_index=0,
                type="host",
            )
            self.local_candidates.append(cand)
        # srflx (NAT 穿透)
        cand = ICECandidate(
            candidate="candidate:3 1 udp 1686052607 8.8.8.8 60000 typ srflx raddr 192.168.1.100 rport 50000",
            type="srflx",
        )
        self.local_candidates.append(cand)

    def _generate_mock_sdp(self, kind: str) -> SessionDescription:
        """生成 mock SDP."""
        sdp_lines = [
            "v=0",
            f"o=- {int(time.time() * 1000)} 2 IN IP4 127.0.0.1",
            "s=-",
            "t=0 0",
            "m=audio 9 UDP/TLS/RTP/SAVPF 111",
            "a=rtpmap:111 opus/48000/2",
            "m=video 9 UDP/TLS/RTP/SAVPF 96",
            "a=rtpmap:96 VP8/90000",
        ]
        return SessionDescription(
            type=kind,
            sdp="\r\n".join(sdp_lines) + "\r\n",
        )

    async def _send_offer(self, to_peer: str, sdp: SessionDescription) -> None:
        """发 offer 信令."""
        sig = Signal(
            type=SignalType.OFFER,
            from_peer=self.peer_id,
            to_peer=to_peer,
            data=sdp.to_dict(),
        )
        self._emit(sig)

    # ============== Data Channel ==============

    def open_data_channel(self, label: str) -> None:
        """打开数据通道."""
        self.data_channels[label] = True
        log.info("data channel '%s' opened (peer=%s)", label, self.peer_id)

    def send_data(self, label: str, payload: bytes) -> bool:
        """发数据 (同步)."""
        if not self.data_channels.get(label):
            return False
        msg = DataChannelMessage(channel=label, payload=payload)
        sig = Signal(
            type=SignalType.CHAT,
            from_peer=self.peer_id,
            data={"channel": label, "payload_b64": msg.encode()},
        )
        self._emit(sig)
        return True

    def close(self) -> None:
        self.state = self.ICE_CLOSED
        self.audio_jitter.clear()
        self.video_jitter.clear()
        self.data_channels.clear()


# =================== SignalingServer ===================

class SignalingServer:
    """WebRTC 信令服务器 (in-process mock).

    生产用 websockets 替换 .register().
    """

    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}
        self.peers: dict[str, Peer] = {}
        self.handlers: list[Callable[[Signal], Awaitable[None]]] = []
        self._lock = asyncio.Lock() if asyncio._get_running_loop() else None

    def register(self, handler: Callable[[Signal], Awaitable[None]]) -> None:
        """注册信号处理器."""
        self.handlers.append(handler)

    def create_room(self, room_id: str = "") -> Room:
        """建房间."""
        rid = room_id or secrets.token_urlsafe(8)
        room = Room(room_id=rid)
        self.rooms[rid] = room
        return room

    def join(self, peer_id: str, room_id: str, name: str = "") -> tuple[Peer, Room]:
        """加入房间."""
        if room_id not in self.rooms:
            self.create_room(room_id)
        room = self.rooms[room_id]
        peer = Peer(peer_id=peer_id, room=room_id, name=name)
        room.add_peer(peer)
        self.peers[peer_id] = peer
        return peer, room

    def leave(self, peer_id: str) -> None:
        if peer_id not in self.peers:
            return
        peer = self.peers.pop(peer_id)
        if peer.room in self.rooms:
            self.rooms[peer.room].remove_peer(peer_id)

    def broadcast(self, signal: Signal, room: Optional[str] = None) -> None:
        """广播信令 (模拟)."""
        target_room = room or signal.room
        if target_room not in self.rooms:
            return
        # 同步模拟: 调所有 handler
        for h in self.handlers:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(h(signal))
                else:
                    loop.run_until_complete(h(signal))
            except Exception as e:
                log.debug("handler error: %s", e)

    def stats(self) -> dict[str, int]:
        return {
            "rooms": len(self.rooms),
            "peers": len(self.peers),
        }


# =================== TURN 配置 ===================

@dataclass
class TURNConfig:
    """TURN server 配置."""
    urls: str = ""                # "turn:turn.example.com:3478"
    username: str = ""
    credential: str = ""
    ttl_seconds: int = 86400      # 1 天


@dataclass
class ICEServers:
    """ICE servers 配置."""
    stun_servers: list[str] = field(default_factory=lambda: [
        "stun:stun.l.google.com:19302",
        "stun:stun1.l.google.com:19302",
    ])
    turn_servers: list[TURNConfig] = field(default_factory=list)


def default_ice_servers() -> ICEServers:
    """默认 ICE servers (LAN 优先, 无 TURN)."""
    return ICEServers(
        stun_servers=[
            "stun:stun.l.google.com:19302",
            "stun:stun1.l.google.com:19302",
            "stun:stun.miwifi.com:3478",  # 小米
        ],
    )


__all__ = [
    "SignalType", "Signal", "ICECandidate",
    "SessionDescription", "Peer", "Room",
    "RTPPacket", "JitterBuffer",
    "DataChannelMessage", "PeerConnection",
    "SignalingServer", "TURNConfig", "ICEServers", "default_ice_servers",
]
