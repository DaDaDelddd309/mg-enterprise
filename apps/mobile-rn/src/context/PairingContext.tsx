/**
 * Pairing Context - 全局配对状态.
 *
 * 跟 W6 mobile.py MobilePairingSession 对接.
 */
import React, {createContext, useCallback, useContext, useEffect, useState} from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

import {mgClient} from '../api/MGClient';

const STORAGE_KEYS = {
  paired: 'mg.paired',
  apiKey: 'mg.apiKey',
  deviceId: 'mg.deviceId',
  deviceName: 'mg.deviceName',
  daemonUrl: 'mg.daemonUrl',
};

export interface PairingInfo {
  apiKey: string;
  deviceId: string;
  deviceName: string;
  daemonUrl: string;
  pairedAtMs: number;
}

export interface PairingContextValue {
  isPaired: boolean;
  pairing: PairingInfo | null;
  isPairing: boolean;
  error: string | null;
  pair: (code: string) => Promise<boolean>;
  unpair: () => Promise<void>;
  setDaemonUrl: (url: string) => void;
  refresh: () => Promise<void>;
}

const PairingContext = createContext<PairingContextValue | null>(null);

function genDeviceId(): string {
  return 'mdrn_' + Math.random().toString(36).slice(2, 12);
}

export const PairingProvider: React.FC<{children: React.ReactNode}> = ({children}) => {
  const [pairing, setPairing] = useState<PairingInfo | null>(null);
  const [isPairing, setIsPairing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const paired = await AsyncStorage.getItem(STORAGE_KEYS.paired);
      if (paired !== '1') {
        setPairing(null);
        return;
      }
      const apiKey = (await AsyncStorage.getItem(STORAGE_KEYS.apiKey)) || '';
      const deviceId = (await AsyncStorage.getItem(STORAGE_KEYS.deviceId)) || genDeviceId();
      const deviceName = (await AsyncStorage.getItem(STORAGE_KEYS.deviceName)) || 'RN Device';
      const daemonUrl = (await AsyncStorage.getItem(STORAGE_KEYS.daemonUrl)) || 'http://daemon.local:8765';
      const info: PairingInfo = {
        apiKey,
        deviceId,
        deviceName,
        daemonUrl,
        pairedAtMs: Date.now(),
      };
      mgClient.setApiKey(apiKey);
      setPairing(info);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const pair = useCallback(
    async (code: string): Promise<boolean> => {
      setIsPairing(true);
      setError(null);
      try {
        const r = await mgClient.pair(code);
        if (!r.ok || !r.api_key) {
          setError(r.error || 'Pairing failed');
          return false;
        }
        const deviceId = (await AsyncStorage.getItem(STORAGE_KEYS.deviceId)) || genDeviceId();
        const deviceName = (await AsyncStorage.getItem(STORAGE_KEYS.deviceName)) || 'RN Device';
        const daemonUrl = mgClient['baseUrl' as keyof typeof mgClient] as unknown as string;
        await AsyncStorage.multiSet([
          [STORAGE_KEYS.paired, '1'],
          [STORAGE_KEYS.apiKey, r.api_key],
          [STORAGE_KEYS.deviceId, deviceId],
          [STORAGE_KEYS.deviceName, deviceName],
          [STORAGE_KEYS.daemonUrl, daemonUrl],
        ]);
        mgClient.setApiKey(r.api_key);
        await refresh();
        return true;
      } catch (e) {
        setError(String(e));
        return false;
      } finally {
        setIsPairing(false);
      }
    },
    [refresh],
  );

  const unpair = useCallback(async () => {
    await AsyncStorage.multiRemove([
      STORAGE_KEYS.paired,
      STORAGE_KEYS.apiKey,
    ]);
    mgClient.setApiKey('');
    setPairing(null);
  }, []);

  const setDaemonUrl = useCallback(
    (url: string) => {
      (mgClient as any).baseUrl = url;
      AsyncStorage.setItem(STORAGE_KEYS.daemonUrl, url).catch(() => {});
    },
    [],
  );

  return (
    <PairingContext.Provider
      value={{
        isPaired: !!pairing,
        pairing,
        isPairing,
        error,
        pair,
        unpair,
        setDaemonUrl,
        refresh,
      }}>
      {children}
    </PairingContext.Provider>
  );
};

export function usePairing(): PairingContextValue {
  const ctx = useContext(PairingContext);
  if (!ctx) throw new Error('usePairing must be inside PairingProvider');
  return ctx;
}
