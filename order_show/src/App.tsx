import React from 'react';
import { Routes, Route } from 'react-router-dom';
import MainLayout from './components/Layout/MainLayout';
import OrderFilterPage from './pages/OrderFilterPage';

const App: React.FC = () => {
  return (
    <MainLayout>
      <Routes>
        <Route path="/" element={<OrderFilterPage />} />
      </Routes>
    </MainLayout>
  );
};

export default App;
