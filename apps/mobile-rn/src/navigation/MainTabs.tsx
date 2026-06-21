/**
 * 主 Tab 导航 - 4 大功能.
 *
 * Chat      - 聊天 (W7 D2)
 * Voice     - 语音唤醒 (W7 D3)
 * Status    - 状态 + 多端切换 (W7 D4)
 * Settings  - 设置 (W7 D4)
 */
import React from 'react';
import {createBottomTabNavigator} from '@react-navigation/bottom-tabs';

import ChatScreen from '../screens/ChatScreen';
import VoiceScreen from '../screens/VoiceScreen';
import StatusScreen from '../screens/StatusScreen';
import SettingsScreen from '../screens/SettingsScreen';
import {Colors} from '../theme';

export type MainTabParamList = {
  Chat: undefined;
  Voice: undefined;
  Status: undefined;
  Settings: undefined;
};

const Tab = createBottomTabNavigator<MainTabParamList>();

const TAB_BAR_STYLE = {
  backgroundColor: Colors.bgElevated,
  borderTopColor: Colors.border,
  paddingTop: 4,
  height: 64,
};

const SCREEN_OPTIONS = {
  headerStyle: {backgroundColor: Colors.bgElevated},
  headerTitleStyle: {color: Colors.text, fontWeight: '600' as const},
  headerTintColor: Colors.text,
  tabBarActiveTintColor: Colors.primary,
  tabBarInactiveTintColor: Colors.textMuted,
  tabBarStyle: TAB_BAR_STYLE,
};

export default function MainTabs(): React.JSX.Element {
  return (
    <Tab.Navigator screenOptions={SCREEN_OPTIONS}>
      <Tab.Screen name="Chat" component={ChatScreen} options={{title: '聊天'}} />
      <Tab.Screen name="Voice" component={VoiceScreen} options={{title: '语音'}} />
      <Tab.Screen name="Status" component={StatusScreen} options={{title: '状态'}} />
      <Tab.Screen name="Settings" component={SettingsScreen} options={{title: '设置'}} />
    </Tab.Navigator>
  );
}
