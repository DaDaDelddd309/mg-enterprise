/**
 * MG Mobile - App 入口
 * Stack 导航: Pairing -> Main (Tabs)
 */
import 'react-native-gesture-handler';
import React from 'react';
import {StatusBar, useColorScheme} from 'react-native';
import {NavigationContainer, DarkTheme, DefaultTheme} from '@react-navigation/native';
import {createNativeStackNavigator} from '@react-navigation/native-stack';

import {PairingProvider, usePairing} from './context/PairingContext';
import PairingScreen from './screens/PairingScreen';
import MainTabs from './navigation/MainTabs';

export type RootStackParamList = {
  Pairing: undefined;
  Main: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

function RootNavigator(): React.JSX.Element {
  const {isPaired} = usePairing();
  return (
    <Stack.Navigator screenOptions={{headerShown: false}}>
      {isPaired ? (
        <Stack.Screen name="Main" component={MainTabs} />
      ) : (
        <Stack.Screen name="Pairing" component={PairingScreen} />
      )}
    </Stack.Navigator>
  );
}

export default function App(): React.JSX.Element {
  const isDark = useColorScheme() === 'dark';
  const theme = isDark ? DarkTheme : DefaultTheme;
  return (
    <PairingProvider>
      <StatusBar barStyle={isDark ? 'light-content' : 'dark-content'} />
      <NavigationContainer theme={theme}>
        <RootNavigator />
      </NavigationContainer>
    </PairingProvider>
  );
}
