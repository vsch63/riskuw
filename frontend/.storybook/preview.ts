/**
 * Storybook Preview Config
 */

import type { Preview } from '@storybook/react';
import React from 'react';
import { ConfigProvider } from 'antd';
import { ThemeProvider } from '../src/design-system/ThemeProvider';
import '../src/styles/globals.css';
import { buildTheme } from '../src/theme';

const preview: Preview = {
  parameters: {
    actions: { argTypesRegex: '^on[A-Z].*' },
    controls: {
      matchers: {
        color: /(background|color)$/i,
        date: /Date$/i,
      },
    },
    backgrounds: {
      default: 'dark',
      values: [
        { name: 'dark', value: '#060d1f' },
        { name: 'light', value: '#ffffff' },
      ],
    },
    theme: {
      // @storybook/addon-themes
      target: 'html',
      themes: {
        dark: { 'data-theme': 'dark' },
        light: { 'data-theme': 'light' },
      },
      default: 'dark',
    },
  },
  decorators: [
    (Story, context) => {
      const theme = context.globals.theme || 'dark';
      return React.createElement(
        ThemeProvider,
        { defaultMode: theme as any },
        React.createElement(
          ConfigProvider,
          { theme: buildTheme(theme as any) },
          React.createElement(Story)
        )
      );
    },
  ],
  globalTypes: {
    theme: {
      description: 'Global theme for components',
      defaultValue: 'dark',
      toolbar: {
        title: 'Theme',
        icon: 'circlehollow',
        items: [
          { value: 'dark', icon: 'circle', title: 'Dark' },
          { value: 'light', icon: 'circle', title: 'Light' },
        ],
        dynamicTitle: true,
      },
    },
  },
};

export default preview;