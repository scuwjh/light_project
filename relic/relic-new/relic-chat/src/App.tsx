import { useEffect } from 'react';
import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { Header } from '@/components/Header';
import { ConversationList } from '@/components/ConversationList';
import { ChatArea } from '@/components/ChatArea';
import { RelicDetailModal } from '@/components/RelicDetailModal';
import { InviteRelicModal } from '@/components/InviteRelicModal';
import { ThemeToggle } from '@/components/ThemeToggle';
import { useRelicStore } from '@/stores/relicStore';
import { useThemeStore } from '@/stores/themeStore';
import { getRecommendedRelics } from '@/services/api';
import { getThemeConfig } from '@/theme';
import styles from './App.module.css';

function App() {
  const setRecommendedRelics = useRelicStore((s) => s.setRecommendedRelics);
  const theme = useThemeStore((s) => s.theme);

  useEffect(() => {
    getRecommendedRelics().then(setRecommendedRelics).catch(console.error);
  }, [setRecommendedRelics]);

  return (
    <ConfigProvider locale={zhCN} theme={getThemeConfig(theme)}>
      <div className={styles.appWrapper}>
        <Header />
        <div className={styles.container}>
          <aside className={styles.sidebar}>
            <ConversationList />
          </aside>
          <main className={styles.main}>
            <ChatArea />
          </main>
          <div className={styles.themeToggle}>
            <ThemeToggle />
          </div>
        </div>
      </div>
      <RelicDetailModal />
      <InviteRelicModal />
    </ConfigProvider>
  );
}

export default App;
