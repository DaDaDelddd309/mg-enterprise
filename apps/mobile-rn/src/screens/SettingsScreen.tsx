/**
 * Settings 屏幕 - 配对信息 + Daemon URL + 多端切换 + 注销.
 */
import React, {useState} from 'react';
import {Alert, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {Colors, Radius, Spacing, Typography} from '../theme';
import {usePairing} from '../context/PairingContext';

export default function SettingsScreen(): React.JSX.Element {
  const {pairing, unpair, setDaemonUrl} = usePairing();
  const [url, setUrl] = useState(pairing?.daemonUrl || 'http://daemon.local:8765');

  const handleUnpair = (): void => {
    Alert.alert(
      '确认注销',
      '注销后需要重新配对, 是否继续?',
      [
        {text: '取消', style: 'cancel'},
        {text: '注销', style: 'destructive', onPress: unpair},
      ],
    );
  };

  const saveUrl = (): void => {
    setDaemonUrl(url);
    Alert.alert('已保存', 'Daemon URL 已更新, 下次请求生效');
  };

  return (
    <SafeAreaView style={styles.safe} edges={['bottom']}>
      <ScrollView contentContainerStyle={styles.content}>
        <Section title="配对信息">
          {pairing ? (
            <>
              <Row label="设备 ID" value={pairing.deviceId} />
              <Row label="设备名" value={pairing.deviceName} />
              <Row label="配对时间" value={new Date(pairing.pairedAtMs).toLocaleString()} />
              <Row label="API Key" value={maskKey(pairing.apiKey)} />
            </>
          ) : (
            <Text style={styles.empty}>未配对</Text>
          )}
        </Section>

        <Section title="Daemon URL">
          <TextInput
            style={styles.input}
            value={url}
            onChangeText={setUrl}
            autoCapitalize="none"
            keyboardType="url"
          />
          <TouchableOpacity style={styles.button} onPress={saveUrl}>
            <Text style={styles.buttonText}>保存</Text>
          </TouchableOpacity>
        </Section>

        <Section title="快捷指令">
          <Text style={styles.helpText}>
            iOS: 在 快捷指令 App 创建 URL 动作, 填 {`{url}/v1/mobile/command`}
            {'\n'}
            Android: 用 Tasker + Intent
            {'\n'}
            Web: 浏览器打开 {`{url}/pwa/`}
          </Text>
        </Section>

        <Section title="危险区">
          <TouchableOpacity style={[styles.button, styles.dangerButton]} onPress={handleUnpair}>
            <Text style={styles.buttonText}>注销设备</Text>
          </TouchableOpacity>
        </Section>

        <Text style={styles.version}>MG Mobile v0.1.0</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

function Section({title, children}: {title: string; children: React.ReactNode}): React.JSX.Element {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      <View style={styles.card}>{children}</View>
    </View>
  );
}

function Row({label, value}: {label: string; value: string}): React.JSX.Element {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue} numberOfLines={1}>{value}</Text>
    </View>
  );
}

function maskKey(k: string): string {
  if (k.length <= 8) return k;
  return k.slice(0, 4) + '...' + k.slice(-4);
}

const styles = StyleSheet.create({
  safe: {flex: 1, backgroundColor: Colors.bg},
  content: {padding: Spacing.md},
  section: {marginBottom: Spacing.lg},
  sectionTitle: {...Typography.caption, color: Colors.textMuted, marginBottom: Spacing.sm, textTransform: 'uppercase', letterSpacing: 1},
  card: {backgroundColor: Colors.bgElevated, borderRadius: Radius.md, padding: Spacing.md},
  row: {flexDirection: 'row', justifyContent: 'space-between', paddingVertical: Spacing.xs},
  rowLabel: {...Typography.caption, color: Colors.textMuted},
  rowValue: {...Typography.body, color: Colors.text, flex: 1, textAlign: 'right', marginLeft: Spacing.md},
  input: {
    backgroundColor: Colors.bg,
    color: Colors.text,
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.sm,
    borderWidth: 1,
    borderColor: Colors.border,
    fontSize: 14,
    marginBottom: Spacing.sm,
  },
  button: {
    backgroundColor: Colors.primary,
    paddingVertical: Spacing.sm,
    paddingHorizontal: Spacing.lg,
    borderRadius: Radius.sm,
    alignItems: 'center',
  },
  dangerButton: {backgroundColor: Colors.danger},
  buttonText: {color: Colors.text, fontWeight: '600'},
  empty: {...Typography.caption, color: Colors.textMuted, fontStyle: 'italic'},
  helpText: {...Typography.caption, color: Colors.textMuted, lineHeight: 20},
  version: {...Typography.caption, color: Colors.textSubtle, textAlign: 'center', marginTop: Spacing.xl},
});
