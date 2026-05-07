import type { ThemeConfig } from 'antd';
import type { ThemeType } from '@/stores/themeStore';

// 默认 Ant Design 主题
export const defaultTheme: ThemeConfig = {
  token: {
    colorPrimary: '#1890ff',
    borderRadius: 6,
  },
};

// shadcn 风格主题
export const shadcnTheme: ThemeConfig = {
  token: {
    // 基础颜色 - shadcn 使用黑白灰为主
    colorPrimary: '#18181b',
    colorBgContainer: '#ffffff',
    colorBgElevated: '#ffffff',
    colorBgLayout: '#fafafa',
    colorBorder: '#e4e4e7',
    colorBorderSecondary: '#f4f4f5',

    // 文字颜色
    colorText: '#18181b',
    colorTextSecondary: '#71717a',
    colorTextTertiary: '#a1a1aa',
    colorTextQuaternary: '#d4d4d8',

    // 圆角 - shadcn 使用较小的圆角
    borderRadius: 6,
    borderRadiusLG: 8,
    borderRadiusSM: 4,
    borderRadiusXS: 2,

    // 阴影 - shadcn 使用更柔和的阴影
    boxShadow: '0 1px 2px 0 rgb(0 0 0 / 0.05)',
    boxShadowSecondary: '0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)',

    // 字体
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    fontSize: 14,

    // 控件尺寸
    controlHeight: 36,
    controlHeightLG: 40,
    controlHeightSM: 32,
  },
  components: {
    Button: {
      primaryColor: '#ffffff',
      colorPrimary: '#18181b',
      colorPrimaryHover: '#27272a',
      colorPrimaryActive: '#3f3f46',
      defaultBorderColor: '#e4e4e7',
      defaultColor: '#18181b',
      defaultBg: '#ffffff',
      defaultHoverBg: '#f4f4f5',
      defaultHoverColor: '#18181b',
      defaultHoverBorderColor: '#d4d4d8',
      borderRadius: 6,
      controlHeight: 36,
      paddingContentHorizontal: 16,
    },
    Input: {
      colorBorder: '#e4e4e7',
      colorBgContainer: '#ffffff',
      hoverBorderColor: '#a1a1aa',
      activeBorderColor: '#18181b',
      activeShadow: '0 0 0 2px rgba(24, 24, 27, 0.1)',
      borderRadius: 6,
      controlHeight: 36,
    },
    Select: {
      colorBorder: '#e4e4e7',
      colorBgContainer: '#ffffff',
      controlHeight: 36,
      borderRadius: 6,
    },
    Modal: {
      borderRadiusLG: 12,
      colorBgElevated: '#ffffff',
      boxShadow: '0 25px 50px -12px rgb(0 0 0 / 0.25)',
    },
    Card: {
      borderRadiusLG: 12,
      colorBorderSecondary: '#e4e4e7',
    },
    Checkbox: {
      colorPrimary: '#18181b',
      colorPrimaryHover: '#27272a',
      borderRadiusSM: 4,
    },
    Avatar: {
      borderRadius: 6,
    },
    Message: {
      borderRadiusLG: 8,
    },
    Popover: {
      borderRadiusLG: 8,
      colorBgElevated: '#ffffff',
      boxShadowSecondary: '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
    },
    Upload: {
      colorBorder: '#e4e4e7',
      colorPrimaryHover: '#27272a',
    },
  },
};

// 卡通风格主题
export const cartoonTheme: ThemeConfig = {
  token: {
    // 基础颜色 - 活泼的糖果色
    colorPrimary: '#ff6b6b',
    colorSuccess: '#51cf66',
    colorWarning: '#fcc419',
    colorError: '#ff6b6b',
    colorInfo: '#339af0',

    colorBgContainer: '#fff9f0',
    colorBgElevated: '#ffffff',
    colorBgLayout: '#fff5eb',
    colorBorder: '#ffd8a8',
    colorBorderSecondary: '#ffe8cc',

    // 文字颜色
    colorText: '#5c4033',
    colorTextSecondary: '#8b7355',
    colorTextTertiary: '#a89078',
    colorTextQuaternary: '#c4b5a5',

    // 圆角 - 卡通风格使用大圆角
    borderRadius: 16,
    borderRadiusLG: 20,
    borderRadiusSM: 12,
    borderRadiusXS: 8,

    // 阴影 - 卡通风格使用彩色阴影
    boxShadow: '0 4px 12px rgba(255, 107, 107, 0.15)',
    boxShadowSecondary: '0 6px 16px rgba(255, 107, 107, 0.2)',

    // 字体 - 圆润的字体
    fontFamily: '"Comic Sans MS", "Noto Sans SC", cursive, sans-serif',
    fontSize: 15,

    // 控件尺寸 - 稍大一些
    controlHeight: 40,
    controlHeightLG: 48,
    controlHeightSM: 36,
  },
  components: {
    Button: {
      primaryColor: '#ffffff',
      colorPrimary: '#ff6b6b',
      colorPrimaryHover: '#ff8787',
      colorPrimaryActive: '#fa5252',
      defaultBorderColor: '#ffd8a8',
      defaultColor: '#5c4033',
      defaultBg: '#fff9f0',
      defaultHoverBg: '#fff5eb',
      defaultHoverColor: '#ff6b6b',
      defaultHoverBorderColor: '#ffb366',
      borderRadius: 16,
      controlHeight: 40,
      paddingContentHorizontal: 20,
    },
    Input: {
      colorBorder: '#ffd8a8',
      colorBgContainer: '#ffffff',
      hoverBorderColor: '#ffb366',
      activeBorderColor: '#ff6b6b',
      activeShadow: '0 0 0 3px rgba(255, 107, 107, 0.2)',
      borderRadius: 16,
      controlHeight: 40,
    },
    Select: {
      colorBorder: '#ffd8a8',
      colorBgContainer: '#ffffff',
      controlHeight: 40,
      borderRadius: 16,
    },
    Modal: {
      borderRadiusLG: 24,
      colorBgElevated: '#ffffff',
      boxShadow: '0 20px 40px rgba(255, 107, 107, 0.25)',
    },
    Card: {
      borderRadiusLG: 20,
      colorBorderSecondary: '#ffd8a8',
    },
    Checkbox: {
      colorPrimary: '#ff6b6b',
      colorPrimaryHover: '#ff8787',
      borderRadiusSM: 6,
    },
    Avatar: {
      borderRadius: 16,
    },
    Message: {
      borderRadiusLG: 16,
    },
    Popover: {
      borderRadiusLG: 16,
      colorBgElevated: '#ffffff',
      boxShadowSecondary: '0 8px 24px rgba(255, 107, 107, 0.2)',
    },
    Upload: {
      colorBorder: '#ffd8a8',
      colorPrimaryHover: '#ff8787',
    },
  },
};

// MUI 风格主题
export const muiTheme: ThemeConfig = {
  token: {
    // 基础颜色 - MUI 经典紫色
    colorPrimary: '#1976d2',
    colorSuccess: '#2e7d32',
    colorWarning: '#ed6c02',
    colorError: '#d32f2f',
    colorInfo: '#0288d1',

    colorBgContainer: '#ffffff',
    colorBgElevated: '#ffffff',
    colorBgLayout: '#f5f5f5',
    colorBorder: 'rgba(0, 0, 0, 0.23)',
    colorBorderSecondary: 'rgba(0, 0, 0, 0.12)',

    // 文字颜色
    colorText: 'rgba(0, 0, 0, 0.87)',
    colorTextSecondary: 'rgba(0, 0, 0, 0.6)',
    colorTextTertiary: 'rgba(0, 0, 0, 0.38)',
    colorTextQuaternary: 'rgba(0, 0, 0, 0.12)',

    // 圆角 - MUI 使用 4px 基础圆角
    borderRadius: 4,
    borderRadiusLG: 8,
    borderRadiusSM: 4,
    borderRadiusXS: 2,

    // 阴影 - MUI elevation 风格
    boxShadow: '0px 2px 1px -1px rgba(0,0,0,0.2), 0px 1px 1px 0px rgba(0,0,0,0.14), 0px 1px 3px 0px rgba(0,0,0,0.12)',
    boxShadowSecondary: '0px 3px 3px -2px rgba(0,0,0,0.2), 0px 3px 4px 0px rgba(0,0,0,0.14), 0px 1px 8px 0px rgba(0,0,0,0.12)',

    // 字体 - Roboto
    fontFamily: 'Roboto, "Helvetica Neue", Arial, sans-serif',
    fontSize: 14,

    // 控件尺寸
    controlHeight: 40,
    controlHeightLG: 48,
    controlHeightSM: 36,
  },
  components: {
    Button: {
      primaryColor: '#ffffff',
      colorPrimary: '#1976d2',
      colorPrimaryHover: '#1565c0',
      colorPrimaryActive: '#0d47a1',
      defaultBorderColor: 'rgba(25, 118, 210, 0.5)',
      defaultColor: '#1976d2',
      defaultBg: 'transparent',
      defaultHoverBg: 'rgba(25, 118, 210, 0.04)',
      defaultHoverColor: '#1976d2',
      defaultHoverBorderColor: '#1976d2',
      borderRadius: 4,
      controlHeight: 36,
      paddingContentHorizontal: 16,
    },
    Input: {
      colorBorder: 'rgba(0, 0, 0, 0.23)',
      colorBgContainer: '#ffffff',
      hoverBorderColor: 'rgba(0, 0, 0, 0.87)',
      activeBorderColor: '#1976d2',
      activeShadow: 'none',
      borderRadius: 4,
      controlHeight: 40,
    },
    Select: {
      colorBorder: 'rgba(0, 0, 0, 0.23)',
      colorBgContainer: '#ffffff',
      controlHeight: 40,
      borderRadius: 4,
    },
    Modal: {
      borderRadiusLG: 4,
      colorBgElevated: '#ffffff',
      boxShadow: '0px 11px 15px -7px rgba(0,0,0,0.2), 0px 24px 38px 3px rgba(0,0,0,0.14), 0px 9px 46px 8px rgba(0,0,0,0.12)',
    },
    Card: {
      borderRadiusLG: 4,
      colorBorderSecondary: 'rgba(0, 0, 0, 0.12)',
    },
    Checkbox: {
      colorPrimary: '#1976d2',
      colorPrimaryHover: '#1565c0',
      borderRadiusSM: 2,
    },
    Avatar: {
      borderRadius: 50,
    },
    Message: {
      borderRadiusLG: 4,
    },
    Popover: {
      borderRadiusLG: 4,
      colorBgElevated: '#ffffff',
      boxShadowSecondary: '0px 5px 5px -3px rgba(0,0,0,0.2), 0px 8px 10px 1px rgba(0,0,0,0.14), 0px 3px 14px 2px rgba(0,0,0,0.12)',
    },
    Upload: {
      colorBorder: 'rgba(0, 0, 0, 0.23)',
      colorPrimaryHover: '#1565c0',
    },
  },
};

const themeMap: Record<ThemeType, ThemeConfig> = {
  default: defaultTheme,
  shadcn: shadcnTheme,
  cartoon: cartoonTheme,
  mui: muiTheme,
};

export const getThemeConfig = (theme: ThemeType): ThemeConfig => {
  return themeMap[theme] || defaultTheme;
};
