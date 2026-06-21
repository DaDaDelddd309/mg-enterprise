/**
 * Voice 屏幕 - 持续监听唤醒词 + 实时 STT 流.
 */
import React, {useEffect, useRef, useState} from 'react';
import {ActivityIndicator, Animated, Easing, StyleSheet, Text, TouchableOpacity, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {mgClient, MGStreamEvent} from '../api/MGClient';
import {Colors, Radius, Spacing, Typography} from '../theme';

interface VoiceState {
  listening: boolean;
  wakeTriggered: boolean;
  partial: string;
  reply: string;
  error: string;
}

const INITIAL: VoiceState = {listening: false, wakeTriggered: false, partial: '', reply: '', error: ''};

export default function VoiceScreen(): React.JSX.Element {
  const [state, setState] = useState<VoiceState>(INITIAL);
  const pulse = useRef(new Animated.Value(0)).current;
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (state.listening) {
      Animated.loop(
        Animated.sequence([
          Animated.timing(pulse, {toValue: 1, duration: 800, easing: Easing.inOut(Easing.ease), useNativeDriver: true}),
          Animated.timing(pulse, {toValue: 0, duration: 800, easing: Easing.inOut(Easing.ease), useNativeDriver: true}),
        ]),
      ).start();
    } else {
      pulse.stopAnimation();
      pulse.setValue(0);
    }
  }, [state.listening, pulse]);

  const start = (): void => {
    setState({listening: true, wakeTriggered: false, partial: '', reply: '', error: ''});
    const ws = mgClient.openStream(handleEvent);
    wsRef.current = ws;
  };

  const stop = (): void => {
    setState(s => ({...s, listening: false}));
    wsRef.current?.close();
    wsRef.current = null;
  };

  const handleEvent = (ev: MGStreamEvent): void => {
    switch (ev.type) {
      case 'wake':
        setState(s => ({...s, wakeTriggered: true}));
        break;
      case 'stt_partial':
        setState(s => ({...s, partial: ev.data?.text || ''}));
        break;
      case 'stt_final':
        setState(s => ({...s, partial: ev.data?.text || ''}));
        break;
      case 'reply_partial':
        setState(s => ({...s, reply: ev.data?.text || s.reply}));
        break;
      case 'reply_final':
        setState(s => ({...s, reply: ev.data?.text || s.reply}));
        break;
      case 'tts_ready':
        break;
      case 'error':
        setState(s => ({...s, error: String(ev.data?.error || JSON.stringify(ev.data))}));
        break;
    }
  };

  const scale = pulse.interpolate({inputRange: [0, 1], outputRange: [1, 1.3]});
  const opacity = pulse.interpolate({inputRange: [0, 1], outputRange: [0.5, 0]});

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>语音模式</Text>
        <Text style={styles.subtitle}>
          {state.listening
            ? state.wakeTriggered
              ? '已唤醒, 请说...'
              : '说 "嗨 MG" 唤醒'
            : '点击开始监听'}
        </Text>

        <View style={styles.orbContainer}>
          {state.listening && (
            <Animated.View
              style={[
                styles.pulseRing,
                {transform: [{scale}], opacity},
              ]}
            />
          )}
          <TouchableOpacity
            style={[
              styles.orb,
              state.listening && styles.orbListening,
              state.wakeTriggered && styles.orbWake,
            ]}
            onPress={state.listening ? stop : start}
            activeOpacity={0.8}>
            <Text style={styles.orbIcon}>
              {state.wakeTriggered ? '🎤' : state.listening ? '👂' : '🔇'}
            </Text>
          </TouchableOpacity>
        </View>

        {state.partial ? (
          <View style={styles.partialBox}>
            <Text style={styles.partialLabel}>识别中:</Text>
            <Text style={styles.partialText}>{state.partial}</Text>
          </View>
        ) : null}

        {state.reply ? (
          <View style={styles.replyBox}>
            <Text style={styles.replyLabel}>MG:</Text>
            <Text style={styles.replyText}>{state.reply}</Text>
          </View>
        ) : null}

        {state.error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{state.error}</Text>
          </View>
        ) : null}

        <View style={styles.controls}>
          {state.listening ? (
            <TouchableOpacity style={[styles.button, styles.stopButton]} onPress={stop}>
              <Text style={styles.buttonText}>停止</Text>
            </TouchableOpacity>
          ) : (
            <TouchableOpacity style={styles.button} onPress={start}>
              <Text style={styles.buttonText}>开始监听</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>
    </SafeAreaView>
  );
}

const ORB_SIZE = 160;
const styles = StyleSheet.create({
  safe: {flex: 1, backgroundColor: Colors.bg},
  container: {flex: 1, padding: Spacing.lg, alignItems: 'center'},
  title: {...Typography.h1, color: Colors.text, marginTop: Spacing.lg},
  subtitle: {...Typography.caption, color: Colors.textMuted, marginTop: Spacing.sm, marginBottom: Spacing.xl},
  orbContainer: {
    width: ORB_SIZE + 60,
    height: ORB_SIZE + 60,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.xl,
  },
  pulseRing: {
    position: 'absolute',
    width: ORB_SIZE,
    height: ORB_SIZE,
    borderRadius: ORB_SIZE / 2,
    backgroundColor: Colors.primary,
  },
  orb: {
    width: ORB_SIZE,
    height: ORB_SIZE,
    borderRadius: ORB_SIZE / 2,
    backgroundColor: Colors.bgElevated,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 3,
    borderColor: Colors.border,
  },
  orbListening: {borderColor: Colors.primary},
  orbWake: {backgroundColor: Colors.primary, borderColor: Colors.primary},
  orbIcon: {fontSize: 60},
  partialBox: {
    width: '100%',
    backgroundColor: Colors.bgElevated,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  partialLabel: {...Typography.caption, color: Colors.textMuted, marginBottom: Spacing.xs},
  partialText: {...Typography.body, color: Colors.text},
  replyBox: {
    width: '100%',
    backgroundColor: Colors.bgElevated,
    borderLeftWidth: 3,
    borderLeftColor: Colors.primary,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  replyLabel: {...Typography.caption, color: Colors.primary, marginBottom: Spacing.xs, fontWeight: '600'},
  replyText: {...Typography.body, color: Colors.text},
  errorBox: {
    width: '100%',
    backgroundColor: Colors.bgElevated,
    borderLeftWidth: 3,
    borderLeftColor: Colors.danger,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  errorText: {...Typography.body, color: Colors.danger},
  controls: {flexDirection: 'row', gap: Spacing.md, marginTop: 'auto', marginBottom: Spacing.lg},
  button: {
    backgroundColor: Colors.primary,
    paddingHorizontal: Spacing.xl,
    paddingVertical: Spacing.md,
    borderRadius: Radius.pill,
    minWidth: 140,
    alignItems: 'center',
  },
  stopButton: {backgroundColor: Colors.danger},
  buttonText: {color: Colors.text, fontSize: 16, fontWeight: '600'},
});
