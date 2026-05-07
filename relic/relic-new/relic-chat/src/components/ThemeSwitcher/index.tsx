import { Dropdown } from 'antd';
import { SkinOutlined } from '@ant-design/icons';
import { useThemeStore, themeConfigs, type ThemeMode } from '@/stores/themeStore';
import styles from './index.module.css';

export function ThemeSwitcher() {
  const { themeMode, setThemeMode } = useThemeStore();

  const items = (Object.keys(themeConfigs) as ThemeMode[]).map((key) => ({
    key,
    label: themeConfigs[key].label,
    onClick: () => setThemeMode(key),
  }));

  return (
    <Dropdown menu={{ items, selectedKeys: [themeMode] }} placement="bottomRight">
      <div className={styles.switcher}>
        <SkinOutlined />
        <span className={styles.label}>{themeConfigs[themeMode].label}</span>
      </div>
    </Dropdown>
  );
}
