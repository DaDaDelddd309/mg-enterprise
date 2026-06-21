/**
 * Status 屏幕 - 实时显示 MG daemon 状态.
 */
import React, {useCallback, useEffect, useState} from 'react';
import {ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {mgClient, MGStatus} from '../api/MGClient';
import {Colors, Radius, Spacing, Typography} from '../theme';
import {usePairing} from '../context/PairingContext';

interface DeviceInfo {
  device_id: string;
  platform: string;
  last_seen_ms: number;
}

export default function StatusScreen(): React.JSX.Element {
  const {pairing} = usePairing();
  const [status, setStatus] = useState<MGStatus | null>(null);
  const [devices, setDevices] = useState<DeviceInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      const s = await mgClient.status();
      setStatus(s);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 10000);
    return () => clearInterval(t);
  }, [refresh]);

  return (
    <SafeAreaView style={styles.safe} edges={['bottom']}>
      <ScrollView
        style={styles.flex}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} tintColor={Colors.primary} />}>
        <View style={styles.header}>
          <View style={[styles.statusDot, {backgroundColor: status?.online ? Colors.success : Colors.danger}]} />
          <Text style={styles.statusTitle}>
            {status?.online ? 'MG 在线' : 'MG 离线'}
          </Text>
        </View>

        {error && <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text></View>}

        {status && (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>本机</Text>
            <Row label="设备" value={pairing?.deviceName || '—'} />
            <Row label="平台" value={pairing ? 'React Native' : '—'} />
            <Row label="API Key" value={pairing?.apiKey ? maskKey(pairing.apiKey) : '未配对'} />
            <Row label="Daemon" value={status.daemon} />
            <Row label="版本" value={status.version || '—'} />
            <Row label="运行时长" value={formatUptime(status.uptime_s)} />
          </View>
        )}

        {devices.length > 0 && (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>已连接设备 ({devices.length})</Text>
            {devices.map(d => (
              <Row key={d.device_id} label={d.device_id} value={d.platform} />
            ))}
          </View>
        )}

        {loading && !status && (
          <View style={styles.center}>
            <ActivityIndicator color={Colors.primary} size="large" />
            <Text style={styles.loadingText}>连接中...</Text>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function Row({label, value}: {label: string; value: string}): React.JSX.Element {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue}>{value}</Text>
    </View>
  );
}

function maskKey(k: string): string {
  if (k.length <= 8) return k;
  return k.slice(0, 4) + '...' + k.slice(-4);
}

function formatUptime(s?: number): string {
  if (!s) return '—';
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

const styles = StyleSheet.create({
  safe: {flex: 1, backgroundColor: Colors.bg},
  flex: {flex: 1},
  content: {padding: Spacing.md},
  header: {flexDirection: 'row', alignItems: 'center', marginBottom: Spacing.lg, gap: Spacing.sm},
  statusDot: {width: 12, height: 12, borderRadius: 6},
  statusTitle: {...Typography.h2, color: Colors.text},
  card: {
    backgroundColor: Colors.bgElevated,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  cardTitle: {...Typography.h3, color: Colors.text, marginBottom: Spacing.sm},
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: Spacing.xs,
  },
  rowLabel: {...Typography.caption, color: Colors.textMuted},
  rowValue: {...Typography.body, color: Colors.text, fontWeight: '500'},
  errorBox: {
    backgroundColor: Colors.bgElevated,
    borderLeftWidth: 3,
    borderLeftColor: Colors.danger,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  errorText: {color: Colors.danger},
  center: {alignItems: 'center', padding: Spacing.xl},
  loadingText: {...Typography.caption, color: Colors.textMuted, marginTop: Spacing.md},
});
