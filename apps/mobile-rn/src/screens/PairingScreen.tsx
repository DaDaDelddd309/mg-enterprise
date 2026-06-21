/**
 * Pairing 屏幕 - 输入 daemon URL + 6 位配对码.
 */
import React, {useState} from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

import {Colors, Radius, Spacing, Typography} from '../theme';
import {usePairing} from '../context/PairingContext';

export default function PairingScreen(): React.JSX.Element {
  const {pair, isPairing, error, setDaemonUrl} = usePairing();
  const [url, setUrl] = useState('http://daemon.local:8765');
  const [code, setCode] = useState('');

  const onPair = async (): Promise<void> => {
    if (code.length !== 6) {
      return;
    }
    setDaemonUrl(url);
    await pair(code);
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={styles.container}>
          <View style={styles.header}>
            <View style={styles.logo}>
              <Text style={styles.logoText}>MG</Text>
            </View>
            <Text style={styles.title}>连接 MG</Text>
            <Text style={styles.subtitle}>
              在电脑端运行 mg daemon 后, 输入 6 位配对码连接
            </Text>
          </View>

          <View style={styles.form}>
            <Text style={styles.label}>Daemon URL</Text>
            <TextInput
              style={styles.input}
              value={url}
              onChangeText={setUrl}
              placeholder="http://daemon.local:8765"
              placeholderTextColor={Colors.textSubtle}
              autoCapitalize="none"
              keyboardType="url"
              editable={!isPairing}
            />

            <Text style={styles.label}>配对码 (6 位)</Text>
            <TextInput
              style={[styles.input, styles.codeInput]}
              value={code}
              onChangeText={t => setCode(t.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6))}
              placeholder="K7F2L9"
              placeholderTextColor={Colors.textSubtle}
              autoCapitalize="characters"
              keyboardType="default"
              maxLength={6}
              editable={!isPairing}
            />

            {error && <Text style={styles.error}>{error}</Text>}

            <TouchableOpacity
              style={[styles.button, isPairing && styles.buttonDisabled]}
              onPress={onPair}
              disabled={isPairing || code.length !== 6}>
              {isPairing ? (
                <ActivityIndicator color={Colors.text} />
              ) : (
                <Text style={styles.buttonText}>配对</Text>
              )}
            </TouchableOpacity>
          </View>

          <View style={styles.footer}>
            <Text style={styles.footerText}>
              配对码 5 分钟内有效, 配对后 30 天免验证
            </Text>
          </View>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {flex: 1, backgroundColor: Colors.bg},
  flex: {flex: 1},
  container: {flex: 1, padding: Spacing.lg, justifyContent: 'center'},
  header: {alignItems: 'center', marginBottom: Spacing.xl},
  logo: {
    width: 80,
    height: 80,
    borderRadius: 20,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.lg,
  },
  logoText: {color: Colors.text, fontSize: 32, fontWeight: '700'},
  title: {...Typography.h1, color: Colors.text, marginBottom: Spacing.sm},
  subtitle: {...Typography.caption, color: Colors.textMuted, textAlign: 'center'},
  form: {marginBottom: Spacing.lg},
  label: {...Typography.caption, color: Colors.textMuted, marginBottom: Spacing.xs, marginTop: Spacing.md},
  input: {
    backgroundColor: Colors.bgInput,
    color: Colors.text,
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    fontSize: 15,
  },
  codeInput: {fontSize: 24, letterSpacing: 8, textAlign: 'center', fontWeight: '700'},
  error: {color: Colors.danger, marginTop: Spacing.md, textAlign: 'center'},
  button: {
    backgroundColor: Colors.primary,
    paddingVertical: Spacing.md,
    borderRadius: Radius.md,
    alignItems: 'center',
    marginTop: Spacing.lg,
  },
  buttonDisabled: {opacity: 0.5},
  buttonText: {color: Colors.text, fontSize: 16, fontWeight: '600'},
  footer: {alignItems: 'center', marginTop: Spacing.lg},
  footerText: {...Typography.caption, color: Colors.textSubtle, textAlign: 'center'},
});
