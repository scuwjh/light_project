import { Button, Tooltip } from 'antd';
import { BgColorsOutlined } from '@ant-design/icons';
import { useThemeStore } from '@/stores/themeStore';
import styles from './index.module.css';

const themeLabels = {
  default: '默认',
  shadcn: 'shadcn',
  cartoon: '卡通',
  mui: 'MUI',
};

const nextThemeLabels = {
  default: 'shadcn',
  shadcn: '卡通',
  cartoon: 'MUI',
  mui: '默认',
};

export function ThemeToggle() {
  const { theme, nextTheme } = useThemeStore();

  return (
    <Tooltip title={`切换到${nextThemeLabels[theme]}风格`}>
      <Button
        type="text"
        icon={<BgColorsOutlined />}
        onClick={nextTheme}
        className={styles.toggle}
      >
        {themeLabels[theme]}
      </Button>
    </Tooltip>
  );
}
