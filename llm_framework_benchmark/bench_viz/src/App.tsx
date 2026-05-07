import { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Layout,
  Menu,
  Space,
  Spin,
  Typography,
} from 'antd'
import './App.css'
import {
  fetchDashboardSnapshot,
  fetchMatrixDetail,
  fetchRunDetail,
  rescanDashboardSnapshot,
} from './api/dashboard'
import { ComparePage } from './pages/ComparePage'
import { MatrixPage } from './pages/MatrixPage'
import { OverviewPage } from './pages/OverviewPage'
import { RunDetailPage } from './pages/RunDetailPage'
import type {
  DashboardSnapshot,
  MatrixDetailResponse,
  RunDetailResponse,
} from './types/dashboard'
import { normalizeDashboardSnapshot } from './utils/dashboard'

const { Header, Content } = Layout
const { Title, Text } = Typography

type RouteState =
  | { page: 'overview' }
  | { page: 'compare' }
  | { page: 'matrix'; matrixId?: string }
  | { page: 'run'; runId: string }

const DEFAULT_SNAPSHOT_API = '/api/snapshot'

function parseHash(hash: string): RouteState {
  const trimmed = hash.replace(/^#/, '')
  if (!trimmed || trimmed === '/') {
    return { page: 'overview' }
  }

  const [pathPart] = trimmed.split('?')
  const parts = pathPart.split('/').filter(Boolean)
  if (parts[0] === 'matrix') {
    return { page: 'matrix', matrixId: parts[1] }
  }
  if (parts[0] === 'compare') {
    return { page: 'compare' }
  }
  if (parts[0] === 'run' && parts[1]) {
    return { page: 'run', runId: parts[1] }
  }
  return { page: 'overview' }
}

function routeToHash(route: RouteState): string {
  if (route.page === 'compare') {
    return '#/compare'
  }
  if (route.page === 'matrix') {
    return route.matrixId ? `#/matrix/${route.matrixId}` : '#/matrix'
  }
  if (route.page === 'run') {
    return `#/run/${route.runId}`
  }
  return '#/'
}

function navigate(route: RouteState): void {
  window.location.hash = routeToHash(route)
}

function getDefaultMatrixId(snapshot: DashboardSnapshot | null): string | undefined {
  if (!snapshot || snapshot.matrices.length === 0) {
    return undefined
  }
  const [latestMatrix] = [...snapshot.matrices].sort(
    (left, right) =>
      (right.started_at ?? right.matrix_id).localeCompare(
        left.started_at ?? left.matrix_id,
      ),
  )
  return latestMatrix?.matrix_id
}

function getDefaultRunId(snapshot: DashboardSnapshot | null): string | undefined {
  if (!snapshot) {
    return undefined
  }
  const recommendedCaseId = snapshot.overview.recommended_case_id
  if (recommendedCaseId) {
    const recommendedCase = snapshot.cases.find(
      (caseItem) => caseItem.case_id === recommendedCaseId,
    )
    if (recommendedCase?.run_ids[0]) {
      return recommendedCase.run_ids[0]
    }
  }
  const [latestRun] = [...snapshot.runs].sort(
    (left, right) =>
      (right.finished_at ?? right.started_at ?? right.run_id).localeCompare(
        left.finished_at ?? left.started_at ?? left.run_id,
      ),
  )
  return latestRun?.run_id
}

function App() {
  const [route, setRoute] = useState<RouteState>(() => parseHash(window.location.hash))
  const [lastMatrixId, setLastMatrixId] = useState<string | null>(null)
  const [snapshot, setSnapshot] = useState<DashboardSnapshot | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [matrixDetail, setMatrixDetail] = useState<MatrixDetailResponse | null>(null)
  const [matrixLoading, setMatrixLoading] = useState(false)
  const [runDetail, setRunDetail] = useState<RunDetailResponse | null>(null)
  const [runLoading, setRunLoading] = useState(false)

  useEffect(() => {
    const onHashChange = () => {
      setRoute(parseHash(window.location.hash))
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    if (route.page === 'matrix' && route.matrixId) {
      setLastMatrixId(route.matrixId)
    }
  }, [route])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    fetchDashboardSnapshot()
      .then((payload) => {
        if (cancelled) {
          return
        }
        const normalizedSnapshot = normalizeDashboardSnapshot(payload)
        setSnapshot(normalizedSnapshot)
        setErrorMessage(null)
        const defaultMatrixId = getDefaultMatrixId(normalizedSnapshot)
        if (route.page === 'matrix' && !route.matrixId && defaultMatrixId) {
          navigate({ page: 'matrix', matrixId: defaultMatrixId })
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setErrorMessage(error.message)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (route.page !== 'matrix') {
      setMatrixDetail(null)
      return
    }
    if (!route.matrixId) {
      return
    }
    let cancelled = false
    setMatrixLoading(true)
    fetchMatrixDetail(route.matrixId)
      .then((payload) => {
        if (!cancelled) {
          setMatrixDetail(payload)
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setErrorMessage(error.message)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setMatrixLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [route])

  useEffect(() => {
    if (route.page !== 'run') {
      setRunDetail(null)
      return
    }
    let cancelled = false
    setRunLoading(true)
    fetchRunDetail(route.runId)
      .then((payload) => {
        if (!cancelled) {
          setRunDetail(payload)
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setErrorMessage(error.message)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setRunLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [route])

  const menuSelectedKey = useMemo(() => {
    if (route.page === 'compare') {
      return 'compare'
    }
    if (route.page === 'matrix') {
      return 'matrix'
    }
    if (route.page === 'run') {
      return 'run'
    }
    return 'overview'
  }, [route])

  const handleRefresh = async () => {
    setRefreshing(true)
    try {
      const payload = await rescanDashboardSnapshot()
      setSnapshot(normalizeDashboardSnapshot(payload.snapshot))
      setErrorMessage(null)
      if (route.page === 'matrix' && route.matrixId) {
        const detail = await fetchMatrixDetail(route.matrixId)
        setMatrixDetail(detail)
      }
      if (route.page === 'run') {
        const detail = await fetchRunDetail(route.runId)
        setRunDetail(detail)
      }
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '刷新失败')
    } finally {
      setRefreshing(false)
    }
  }

  const renderContent = () => {
    if (loading) {
      return (
        <div className="dashboard-empty">
          <Spin size="large" />
        </div>
      )
    }

    if (!snapshot) {
      return (
        <div className="dashboard-empty">
          <Alert
            type="error"
            showIcon
            title="未加载到 dashboard 快照"
            description={errorMessage ?? '请检查本地 API 是否启动。'}
          />
        </div>
      )
    }

    if (route.page === 'matrix') {
      return (
        <MatrixPage
          matrixDetail={matrixDetail}
          loading={matrixLoading}
          snapshot={snapshot}
          onOpenRun={(runId) => {
            if (route.page === 'matrix' && route.matrixId) {
              setLastMatrixId(route.matrixId)
            }
            navigate({ page: 'run', runId })
          }}
          onSelectMatrix={(matrixId) => navigate({ page: 'matrix', matrixId })}
        />
      )
    }

    if (route.page === 'compare') {
      return (
        <ComparePage
          onOpenRun={(runId) => navigate({ page: 'run', runId })}
          snapshot={snapshot}
        />
      )
    }

    if (route.page === 'run') {
      return (
        <RunDetailPage
          loading={runLoading}
          onBackToMatrix={() =>
            navigate({
              page: 'matrix',
              matrixId: lastMatrixId ?? getDefaultMatrixId(snapshot),
            })
          }
          runDetail={runDetail}
        />
      )
    }

    return (
      <OverviewPage
        onOpenMatrix={(matrixId) => navigate({ page: 'matrix', matrixId })}
        onOpenRun={(runId) => navigate({ page: 'run', runId })}
        snapshot={snapshot}
      />
    )
  }

  return (
    <Layout className="dashboard-shell">
      <Header className="dashboard-header">
        <div>
          <Text className="dashboard-eyebrow">LLM Framework Benchmark Dashboard</Text>
          <Title level={3} className="dashboard-title">
            交叉实验结果看板
          </Title>
          <Text type="secondary">默认读取 {DEFAULT_SNAPSHOT_API} 快照</Text>
        </div>
        <Space>
          <Button onClick={() => navigate({ page: 'overview' })}>结论首页</Button>
          <Button type="primary" loading={refreshing} onClick={handleRefresh}>
            重新扫描
          </Button>
        </Space>
      </Header>
      <Layout>
        <Menu
          className="dashboard-menu"
          items={[
            { key: 'overview', label: '结论' },
            { key: 'compare', label: '对比' },
            { key: 'matrix', label: '矩阵' },
            { key: 'run', label: '单次 Run' },
          ]}
          mode="horizontal"
          onClick={(event) => {
            if (event.key === 'compare') {
              navigate({ page: 'compare' })
              return
            }
            if (event.key === 'matrix') {
              const matrixId = getDefaultMatrixId(snapshot)
              navigate({ page: 'matrix', matrixId })
              return
            }
            if (event.key === 'run') {
              const runId = getDefaultRunId(snapshot)
              if (runId) {
                navigate({ page: 'run', runId })
              }
              return
            }
            if (event.key === 'overview') {
              navigate({ page: 'overview' })
            }
          }}
          selectedKeys={[menuSelectedKey]}
        />
        <Content className="dashboard-content">
          {errorMessage ? (
            <Alert
              className="dashboard-alert"
              type="warning"
              showIcon
              title="存在加载异常"
              description={errorMessage}
            />
          ) : null}
          {renderContent()}
        </Content>
      </Layout>
    </Layout>
  )
}

export default App
