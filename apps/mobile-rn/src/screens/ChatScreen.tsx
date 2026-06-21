/**
 * Chat 屏幕 - 跟 MG 文字对话 + 语音输入.
 */
import React, {useCallback, useEffect, useRef, useState} from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {mgClient, MGCommandReply} from '../api/MGClient';
import {Colors, Radius, Spacing, Typography} from '../theme';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  text: string;
  ts_ms: number;
  audio_url?: string;
  pending?: boolean;
  error?: string;
}

export default function ChatScreen(): React.JSX.Element {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'sys_0',
      role: 'system',
      text: 'MG 已就绪, 问我任何问题',
      ts_ms: Date.now(),
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(false);
  const listRef = useRef<FlatList<ChatMessage>>(null);

  useEffect(() => {
    setTimeout(() => listRef.current?.scrollToEnd({animated: true}), 50);
  }, [messages.length]);

  const send = useCallback(async (text: string): Promise<void> => {
    if (!text.trim() || sending) return;
    const userMsg: ChatMessage = {
      id: 'u_' + Date.now(),
      role: 'user',
      text: text.trim(),
      ts_ms: Date.now(),
    };
    const pendingMsg: ChatMessage = {
      id: 'a_' + Date.now(),
      role: 'assistant',
      text: '',
      ts_ms: Date.now(),
      pending: true,
    };
    setMessages(prev => [...prev, userMsg, pendingMsg]);
    setInput('');
    setSending(true);
    try {
      const r: MGCommandReply = await mgClient.command(text.trim());
      setMessages(prev =>
        prev.map(m =>
          m.id === pendingMsg.id
            ? {...m, text: r.reply, pending: false, audio_url: r.audio_url}
            : m,
        ),
      );
    } catch (e) {
      setMessages(prev =>
        prev.map(m =>
          m.id === pendingMsg.id
            ? {...m, text: '', pending: false, error: String(e)}
            : m,
        ),
      );
    } finally {
      setSending(false);
    }
  }, [sending]);

  const toggleRecord = (): void => {
    if (recording) {
      setRecording(false);
    } else {
      setRecording(true);
    }
  };

  const renderMessage = ({item}: {item: ChatMessage}): React.JSX.Element => {
    const isUser = item.role === 'user';
    const isSystem = item.role === 'system';
    if (isSystem) {
      return (
        <View style={styles.systemMsg}>
          <Text style={styles.systemText}>{item.text}</Text>
        </View>
      );
    }
    return (
      <View style={[styles.bubble, isUser ? styles.userBubble : styles.assistantBubble]}>
        {item.pending ? (
          <View style={styles.pendingRow}>
            <ActivityIndicator color={Colors.text} size="small" />
            <Text style={[styles.bubbleText, styles.pendingText]}>MG 思考中...</Text>
          </View>
        ) : item.error ? (
          <Text style={[styles.bubbleText, styles.errorText]}>错误: {item.error}</Text>
        ) : (
          <Text style={styles.bubbleText}>{item.text}</Text>
        )}
      </View>
    );
  };

  return (
    <SafeAreaView style={styles.safe} edges={['bottom']}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <FlatList
          ref={listRef}
          data={messages}
          renderItem={renderMessage}
          keyExtractor={item => item.id}
          contentContainerStyle={styles.list}
          onContentSizeChange={() => listRef.current?.scrollToEnd({animated: true})}
        />
        <View style={styles.inputBar}>
          <TouchableOpacity
            style={[styles.micButton, recording && styles.micButtonActive]}
            onPress={toggleRecord}>
            <Text style={styles.micIcon}>{recording ? '⏹' : '🎙'}</Text>
          </TouchableOpacity>
          <TextInput
            style={styles.input}
            value={input}
            onChangeText={setInput}
            placeholder={recording ? '正在听...' : '输入消息...'}
            placeholderTextColor={Colors.textSubtle}
            multiline
            editable={!recording}
            onSubmitEditing={() => send(input)}
            returnKeyType="send"
          />
          <TouchableOpacity
            style={[styles.sendButton, !input.trim() && styles.sendButtonDisabled]}
            onPress={() => send(input)}
            disabled={!input.trim() || sending}>
            <Text style={styles.sendIcon}>➤</Text>
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {flex: 1, backgroundColor: Colors.bg},
  flex: {flex: 1},
  list: {padding: Spacing.md, paddingBottom: Spacing.lg},
  systemMsg: {alignItems: 'center', marginVertical: Spacing.md},
  systemText: {...Typography.caption, color: Colors.textSubtle, fontStyle: 'italic'},
  bubble: {
    maxWidth: '80%',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.lg,
    marginVertical: Spacing.xs,
  },
  userBubble: {alignSelf: 'flex-end', backgroundColor: Colors.primary, borderBottomRightRadius: 4},
  assistantBubble: {alignSelf: 'flex-start', backgroundColor: Colors.bgElevated, borderBottomLeftRadius: 4},
  bubbleText: {...Typography.body, color: Colors.text},
  pendingRow: {flexDirection: 'row', alignItems: 'center', gap: Spacing.sm},
  pendingText: {color: Colors.textMuted, fontStyle: 'italic'},
  errorText: {color: Colors.danger},
  inputBar: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    padding: Spacing.sm,
    backgroundColor: Colors.bgElevated,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    gap: Spacing.sm,
  },
  micButton: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: Colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  micButtonActive: {backgroundColor: Colors.recording},
  micIcon: {fontSize: 20},
  input: {
    flex: 1,
    backgroundColor: Colors.bg,
    color: Colors.text,
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.lg,
    borderWidth: 1,
    borderColor: Colors.border,
    maxHeight: 100,
    fontSize: 15,
  },
  sendButton: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendButtonDisabled: {opacity: 0.3},
  sendIcon: {color: Colors.text, fontSize: 18, fontWeight: '700'},
});
