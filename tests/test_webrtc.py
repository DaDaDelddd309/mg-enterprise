"""WebRTC P2P 测试 (W8 D3-D4)."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, r"D:\MG_MGX")

from mg.webrtc import (
    ICECandidate,
    ICEServers,
    JitterBuffer,
    Peer,
    PeerConnection,
    Room,
    RTPPacket,
    SessionDescription,
    Signal,
    SignalType,
    SignalingServer,
    TURNConfig,
    default_ice_servers,
)


# ============== Signal ==============

def test_signal_serialize() -> bool:
    """Signal JSON 序列化."""
    s = Signal(type=SignalType.OFFER, from_peer="p1", to_peer="p2", data={"sdp": "v=0"})
    js = s.to_json()
    s2 = Signal.from_json(js)
    assert s2.type == SignalType.OFFER
    assert s2.from_peer == "p1"
    assert s2.to_peer == "p2"
    assert s2.data["sdp"] == "v=0"
    print("  [PASS] test_signal_serialize")
    return True


def test_signal_types() -> bool:
    """Signal 8 种类型."""
    assert len(list(SignalType)) >= 8
    print(f"  [PASS] test_signal_types ({len(list(SignalType))} types)")
    return True


# ============== ICE Candidate ==============

def test_ice_parse() -> bool:
    """ICE candidate 解析."""
    cand = ICECandidate(
        candidate="candidate:1 1 udp 2122260223 192.168.1.2 50000 typ host",
    )
    assert cand.address == "192.168.1.2"
    assert cand.port == 50000
    assert cand.protocol == "udp"
    assert cand.type == "host"
    print(f"  [PASS] test_ice_parse ({cand.address}:{cand.port})")
    return True


def test_ice_srflx() -> bool:
    """ICE srflx 解析."""
    cand = ICECandidate(
        candidate="candidate:2 1 udp 1686052607 8.8.8.8 60000 typ srflx raddr 10.0.0.1 rport 50000",
    )
    assert cand.type == "srflx"
    assert cand.address == "8.8.8.8"
    assert cand.port == 60000
    print(f"  [PASS] test_ice_srflx ({cand.type})")
    return True


# ============== SDP ==============

def test_sdp_offer() -> bool:
    """SDP offer 序列化."""
    sdp = SessionDescription(type="offer", sdp="v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\n")
    d = sdp.to_dict()
    assert d["type"] == "offer"
    assert "v=0" in d["sdp"]
    sdp2 = SessionDescription.from_dict(d)
    assert sdp2.sdp == sdp.sdp
    print("  [PASS] test_sdp_offer")
    return True


# ============== Room ==============

def test_room_basic() -> bool:
    """Room 基础."""
    room = Room(room_id="r1")
    assert room.room_id == "r1"
    assert len(room.peers) == 0
    p = Peer(peer_id="p1", room="r1", name="Alice")
    room.add_peer(p)
    assert len(room.peers) == 1
    pl = room.peer_list()
    assert pl[0]["name"] == "Alice"
    room.remove_peer("p1")
    assert len(room.peers) == 0
    print("  [PASS] test_room_basic (add/list/remove)")
    return True


def test_peer_alive() -> bool:
    """Peer 心跳."""
    p = Peer(peer_id="p1", room="r1")
    assert p.is_alive()
    p.last_seen_ms -= 60_000  # 1 分钟前
    assert not p.is_alive(timeout_ms=30_000)
    print("  [PASS] test_peer_alive (heartbeat)")
    return True


# ============== Jitter Buffer ==============

def test_jitter_basic() -> bool:
    """Jitter 基础."""
    jb = JitterBuffer()
    for i in range(10):
        jb.push(RTPPacket(seq=i, ts_ms=i * 20, payload=b"x" * 100))
    assert jb.stats()["inserted"] == 10
    out = jb.pop_playable(0)
    assert len(out) == 10
    assert out[0].seq == 0
    assert out[-1].seq == 9
    print("  [PASS] test_jitter_basic (10 packets, in-order)")
    return True


def test_jitter_reorder() -> bool:
    """Jitter 乱序处理."""
    jb = JitterBuffer()
    # 乱序塞入
    for seq in [3, 1, 4, 0, 2]:
        jb.push(RTPPacket(seq=seq, ts_ms=seq * 20, payload=b"x"))
    out = jb.pop_playable(0)
    # pop_playable 应该按序输出 0, 1, 2 (3, 4 可能)
    assert out[0].seq == 0
    print(f"  [PASS] test_jitter_reorder ({len(out)} ordered)")
    return True


def test_jitter_drop_old() -> bool:
    """Jitter 丢旧包."""
    jb = JitterBuffer()
    jb.push(RTPPacket(seq=100, ts_ms=0, payload=b"x"))
    jb._expected_seq = 200  # 期望很远
    # 塞个旧包
    jb.push(RTPPacket(seq=50, ts_ms=0, payload=b"x"))
    stats = jb.stats()
    assert stats["dropped"] >= 1
    print(f"  [PASS] test_jitter_drop_old (dropped={stats['dropped']})")
    return True


def test_jitter_overflow() -> bool:
    """Jitter 满了丢包."""
    jb = JitterBuffer(max_size=5)
    for i in range(20):
        jb.push(RTPPacket(seq=i, ts_ms=0, payload=b"x"))
    assert len(jb._buf) <= 5
    print(f"  [PASS] test_jitter_overflow (buf={len(jb._buf)}/5)")
    return True


def test_jitter_duplicate() -> bool:
    """Jitter 重复包."""
    jb = JitterBuffer()
    jb.push(RTPPacket(seq=1, ts_ms=0, payload=b"x"))
    jb.push(RTPPacket(seq=1, ts_ms=0, payload=b"x"))  # 重复
    assert len(jb._buf) == 1
    print("  [PASS] test_jitter_duplicate (no dup)")
    return True


def test_jitter_stats() -> bool:
    """Jitter 统计."""
    jb = JitterBuffer()
    for i in range(5):
        jb.push(RTPPacket(seq=i, ts_ms=0, payload=b"x"))
    s = jb.stats()
    assert s["buffered"] == 5
    assert s["inserted"] == 5
    assert s["dropped"] == 0
    print(f"  [PASS] test_jitter_stats ({s})")
    return True


# ============== PeerConnection ==============

def test_pc_gather_candidates() -> bool:
    """PC 收 candidate."""
    pc = PeerConnection(peer_id="p1")
    pc._gather_local_candidates()
    assert len(pc.local_candidates) >= 2
    assert any(c.type == "host" for c in pc.local_candidates)
    print(f"  [PASS] test_pc_gather_candidates ({len(pc.local_candidates)} cands)")
    return True


def test_pc_data_channel() -> bool:
    """PC 数据通道."""
    pc = PeerConnection(peer_id="p1")
    pc.open_data_channel("chat")
    assert pc.data_channels["chat"] is True
    # 没 send_signal, 不会发
    sent = pc.send_data("chat", b"hello")
    assert sent is True
    print("  [PASS] test_pc_data_channel (chat open)")
    return True


def test_pc_data_channel_closed() -> bool:
    """PC 关闭通道."""
    pc = PeerConnection(peer_id="p1")
    sent = pc.send_data("notopen", b"x")
    assert sent is False
    print("  [PASS] test_pc_data_channel_closed (rejected)")
    return True


def test_pc_close() -> bool:
    """PC 关闭."""
    pc = PeerConnection(peer_id="p1")
    pc.open_data_channel("a")
    pc.audio_jitter.push(RTPPacket(seq=0, ts_ms=0, payload=b"x"))
    pc.close()
    assert pc.state == PeerConnection.ICE_CLOSED
    assert pc.audio_jitter.stats()["buffered"] == 0
    assert "a" not in pc.data_channels
    print("  [PASS] test_pc_close (cleared)")
    return True


def test_pc_create_offer() -> bool:
    """PC 创建 offer."""
    pc = PeerConnection(peer_id="p1")
    sdp = asyncio.run(pc.create_offer("p2"))
    assert sdp is not None
    assert sdp.type == "offer"
    assert "v=0" in sdp.sdp
    assert pc.local_sdp == sdp
    print("  [PASS] test_pc_create_offer")
    return True


def test_pc_handle_offer_answer() -> bool:
    """PC 处理 offer/answer."""
    pc1 = PeerConnection(peer_id="p1")
    pc2 = PeerConnection(peer_id="p2")
    offer = asyncio.run(pc1.create_offer("p2"))
    # pc2 处理 offer
    answer = asyncio.run(pc2.handle_offer(offer))
    assert answer.type == "answer"
    # pc1 收到 answer
    asyncio.run(pc1.handle_answer(answer))
    assert pc1.state == PeerConnection.ICE_CONNECTED
    print(f"  [PASS] test_pc_handle_offer_answer (state={pc1.state})")
    return True


# ============== Signaling Server ==============

def test_signaling_create_room() -> bool:
    """信令建房间."""
    s = SignalingServer()
    room = s.create_room("r1")
    assert room.room_id == "r1"
    assert "r1" in s.rooms
    print("  [PASS] test_signaling_create_room")
    return True


def test_signaling_join_leave() -> bool:
    """信令加入/离开."""
    s = SignalingServer()
    p, room = s.join("p1", "r1", name="Alice")
    assert p.peer_id == "p1"
    assert room.room_id == "r1"
    assert "p1" in s.peers
    s.leave("p1")
    assert "p1" not in s.peers
    assert "p1" not in room.peers
    print("  [PASS] test_signaling_join_leave")
    return True


def test_signaling_auto_create_room() -> bool:
    """信令自动建房间."""
    s = SignalingServer()
    p, room = s.join("p1", "newroom")
    assert room.room_id == "newroom"
    assert "newroom" in s.rooms
    print("  [PASS] test_signaling_auto_create_room")
    return True


def test_signaling_stats() -> bool:
    """信令统计."""
    s = SignalingServer()
    s.create_room("r1")
    s.create_room("r2")
    s.join("p1", "r1")
    s.join("p2", "r1")
    s.join("p3", "r2")
    stats = s.stats()
    assert stats["rooms"] == 2
    assert stats["peers"] == 3
    print(f"  [PASS] test_signaling_stats ({stats})")
    return True


# ============== ICE / TURN ==============

def test_default_ice() -> bool:
    """默认 ICE servers."""
    s = default_ice_servers()
    assert len(s.stun_servers) >= 2
    assert s.turn_servers == []
    print(f"  [PASS] test_default_ice ({len(s.stun_servers)} STUN)")
    return True


def test_turn_config() -> bool:
    """TURN config."""
    t = TURNConfig(
        urls="turn:turn.example.com:3478",
        username="user",
        credential="pass",
        ttl_seconds=3600,
    )
    assert t.urls == "turn:turn.example.com:3478"
    assert t.ttl_seconds == 3600
    print("  [PASS] test_turn_config")
    return True


def test_ice_servers_with_turn() -> bool:
    """ICE 含 TURN."""
    s = ICEServers(
        stun_servers=["stun:stun.example.com:3478"],
        turn_servers=[
            TURNConfig(urls="turn:turn.example.com:3478", username="u", credential="c"),
        ],
    )
    assert len(s.turn_servers) == 1
    print(f"  [PASS] test_ice_servers_with_turn (1 STUN + 1 TURN)")
    return True


# ============================================================


def main() -> None:
    print("=" * 60)
    print("WebRTC P2P 测试 (W8 D3-D4)")
    print("=" * 60)
    tests = [
        test_signal_serialize,
        test_signal_types,
        test_ice_parse,
        test_ice_srflx,
        test_sdp_offer,
        test_room_basic,
        test_peer_alive,
        test_jitter_basic,
        test_jitter_reorder,
        test_jitter_drop_old,
        test_jitter_overflow,
        test_jitter_duplicate,
        test_jitter_stats,
        test_pc_gather_candidates,
        test_pc_data_channel,
        test_pc_data_channel_closed,
        test_pc_close,
        test_pc_create_offer,
        test_pc_handle_offer_answer,
        test_signaling_create_room,
        test_signaling_join_leave,
        test_signaling_auto_create_room,
        test_signaling_stats,
        test_default_ice,
        test_turn_config,
        test_ice_servers_with_turn,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            if t():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
            import traceback
            traceback.print_exc()
    print()
    print(f"Total: {passed}/{passed + failed} tests passed")
    if failed == 0:
        print("[OK] All WebRTC tests passed")
    else:
        print(f"[FAIL] {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
