import React from 'react'
import { Spin, Select } from 'antd'
import { LineChart } from './LineChart'
import type { ExperimentInfo, BenchmarkData } from '../utils'

interface SingleModelAnalysisProps {
    selectedModel: string | null
    loadingData: boolean
    modelGroups: Map<string, ExperimentInfo[]>
    benchmarkData: Map<string, Map<string, BenchmarkData>>
    selectedBenchmarkType: string
    onBenchmarkTypeChange: (value: string) => void
    benchmarkTypes: Array<{ key: string; label: string }>
}

interface BenchmarkResult {
    throughput: number
    avg_latency: number
    time_to_first_token: number
    p50_latency: number
    p90_latency: number
    p99_latency: number
    config?: Record<string, string | number>
}

interface ChartDataPoint {
    x: string | number
    y: number
    category: string
}

type MetricKey = 'ttft' | 'throughput' | 'latency' | 'p50Latency' | 'p90Latency' | 'p99Latency'

interface MetricSection {
    name: string
    metricKey: MetricKey
    yLabel: string
    charts: Array<{ concurrency: number; data: ChartDataPoint[] }>
}

interface ExperimentWithData {
    exp: ExperimentInfo
    data: Map<string, BenchmarkData> | undefined
}

const METRIC_FIELD_MAP: Record<MetricKey, keyof BenchmarkResult> = {
    'ttft': 'time_to_first_token',
    'throughput': 'throughput',
    'latency': 'avg_latency',
    'p50Latency': 'p50_latency',
    'p90Latency': 'p90_latency',
    'p99Latency': 'p99_latency',
}

const sortByX = (a: ChartDataPoint, b: ChartDataPoint) => {
    const numA = parseFloat(String(a.x))
    const numB = parseFloat(String(b.x))
    if (!isNaN(numA) && !isNaN(numB)) {
        return numA - numB
    }
    return String(a.x).localeCompare(String(b.x))
}

const groupAndSortByInputOutput = (items: ExperimentWithData[]) => {
    const grouped = new Map<string, ExperimentWithData[]>()
    items.forEach((item) => {
        const groupKey = `I${item.exp.inputLen}_O${item.exp.outputLen}`
        if (!grouped.has(groupKey)) grouped.set(groupKey, [])
        grouped.get(groupKey)!.push(item)
    })

    return Array.from(grouped.entries()).sort(([keyA], [keyB]) => {
        const matchA = keyA.match(/I(\d+)_O(\d+)/)!
        const matchB = keyB.match(/I(\d+)_O(\d+)/)!
        const inputA = parseInt(matchA[1])
        const inputB = parseInt(matchB[1])
        const outputA = parseInt(matchA[2])
        const outputB = parseInt(matchB[2])
        if (inputA !== inputB) return inputA - inputB
        return outputA - outputB
    })
}

const processChartData = (
    experiments: ExperimentInfo[],
    benchmarkData: Map<string, Map<string, BenchmarkData>>,
    benchmarkTypeKey: string,
): { sections: MetricSection[]; hasData: boolean } => {
    const isConcurrencyServer = benchmarkTypeKey === 'concurrency_server'
    const isInputLengthServer = benchmarkTypeKey === 'input_length_server'
    const isMaxTokensServer = benchmarkTypeKey === 'max_tokens_server'

    const experimentsWithData = experiments
        .map((exp) => ({ exp, data: benchmarkData.get(exp.fullName) }))
        .filter((item): item is ExperimentWithData => item.data !== undefined)

    if (experimentsWithData.length === 0) {
        return { sections: [], hasData: false }
    }

    const concurrencyLevels = Array.from(new Set(experimentsWithData.map(e => e.exp.concurrency))).sort((a, b) => a - b)

    const metricSections: Array<{ name: string; metricKey: MetricKey; yLabel: string }> = [
        { name: 'Time to First Token', metricKey: 'ttft', yLabel: 'TTFT (s)' },
        { name: 'Throughput', metricKey: 'throughput', yLabel: 'Throughput (tokens/s)' },
        { name: 'Average Latency', metricKey: 'latency', yLabel: 'Latency (s)' },
        { name: 'P50 Latency', metricKey: 'p50Latency', yLabel: 'Latency (s)' },
        { name: 'P90 Latency', metricKey: 'p90Latency', yLabel: 'Latency (s)' },
        { name: 'P99 Latency', metricKey: 'p99Latency', yLabel: 'Latency (s)' },
    ]

    const extractMetricData = (
        items: ExperimentWithData[],
        metricKey: MetricKey,
        getXValue: (item: ExperimentWithData, result: BenchmarkResult) => string | number,
        dataKey: string
    ): ChartDataPoint[] => {
        const chartData: ChartDataPoint[] = []
        const sortedGroups = groupAndSortByInputOutput(items)

        sortedGroups.forEach(([groupKey, groupItems]) => {
            const match = groupKey.match(/I(\d+)_O(\d+)/)!
            const inputVal = parseInt(match[1])
            const outputVal = parseInt(match[2])
            const category = (inputVal === 0 && outputVal === 0)
                ? 'Default'
                : `Input=${match[1]}, Output=${match[2]}`

            groupItems.forEach((item) => {
                const data = item.data?.get(dataKey)
                if (!data?.results || data.results.length === 0) return

                data.results.forEach((result) => {
                    const resultField = METRIC_FIELD_MAP[metricKey]
                    chartData.push({
                        x: getXValue(item, result),
                        y: result[resultField] as number,
                        category
                    })
                })
            })
        })

        return chartData.sort(sortByX)
    }

    const sections: MetricSection[] = []

    metricSections.forEach((metric) => {
        if (isConcurrencyServer) {
            const chartData = extractMetricData(
                experimentsWithData,
                metric.metricKey,
                (item) => item.exp.concurrency,
                'default_server'
            )

            if (chartData.length > 0) {
                sections.push({
                    name: metric.name,
                    metricKey: metric.metricKey,
                    yLabel: metric.yLabel,
                    charts: [{ concurrency: -1, data: chartData }]
                })
            }
        } else if (isInputLengthServer || isMaxTokensServer) {
            const metricCharts: Array<{ concurrency: number; data: ChartDataPoint[] }> = []

            concurrencyLevels.forEach((concurrency) => {
                const itemsWithConcurrency = experimentsWithData.filter(e => e.exp.concurrency === concurrency)
                const chartData = extractMetricData(
                    itemsWithConcurrency,
                    metric.metricKey,
                    (item) => {
                        if (isInputLengthServer) {
                            return item.exp.inputLen
                        } else if (isMaxTokensServer) {
                            return item.exp.outputLen
                        }
                        return 'default'
                    },
                    'default_server'
                )

                if (chartData.length > 0) {
                    metricCharts.push({ concurrency, data: chartData })
                }
            })

            if (metricCharts.length > 0) {
                sections.push({
                    name: metric.name,
                    metricKey: metric.metricKey,
                    yLabel: metric.yLabel,
                    charts: [{ concurrency: -1, data: metricCharts.flatMap(c => c.data.map(d => ({...d, series: `Concurrency: ${c.concurrency}`}))) }]
                })
            }
        } else {
            const metricCharts: Array<{ concurrency: number; data: ChartDataPoint[] }> = []

            concurrencyLevels.forEach((concurrency) => {
                const itemsWithConcurrency = experimentsWithData.filter(e => e.exp.concurrency === concurrency)
                const chartData = extractMetricData(
                    itemsWithConcurrency,
                    metric.metricKey,
                    (_, result) => {
                        const config = result.config
                        return config && Object.keys(config).length > 0
                            ? String(config[Object.keys(config)[0]])
                            : 'default'
                    },
                    benchmarkTypeKey
                )

                if (chartData.length > 0) {
                    metricCharts.push({ concurrency, data: chartData })
                }
            })

            if (metricCharts.length > 0) {
                sections.push({
                    name: metric.name,
                    metricKey: metric.metricKey,
                    yLabel: metric.yLabel,
                    charts: [{ concurrency: -1, data: metricCharts.flatMap(c => c.data.map(d => ({...d, series: `Concurrency: ${c.concurrency}`}))) }]
                })
            }
        }
    })

    return { sections, hasData: sections.some(s => s.charts.length > 0) }
}

export const SingleModelAnalysis: React.FC<SingleModelAnalysisProps> = ({
    selectedModel,
    loadingData,
    modelGroups,
    benchmarkData,
    selectedBenchmarkType,
    onBenchmarkTypeChange,
    benchmarkTypes,
}) => {
    const getSectionsData = (): { sections: MetricSection[]; hasData: boolean } => {
        if (!selectedModel || !modelGroups.has(selectedModel)) {
            return { sections: [], hasData: false }
        }
        const experiments = modelGroups.get(selectedModel)!
        return processChartData(experiments, benchmarkData, selectedBenchmarkType)
    }
    const { sections, hasData } = getSectionsData()

    if (!selectedModel) {
        return (
            <div className="text-center mt-10 text-gray-500">
                Select a model from the sidebar to view performance analysis.
            </div>
        )
    }

    return (
        <div>
            <div className="mb-6">
                <h2 className="text-xl mb-4 font-semibold">
                    Performance Analysis: {selectedModel}
                </h2>
                <Select
                    value={selectedBenchmarkType}
                    onChange={onBenchmarkTypeChange}
                    style={{ width: 250 }}
                    options={benchmarkTypes.map((bt) => ({
                        value: bt.key,
                        label: bt.label,
                    }))}
                />
            </div>
            {loadingData ? (
                <div className="text-center mt-10">
                    <Spin size="large" />
                </div>
            ) : !hasData ? (
                <div className="text-center text-gray-500">
                    No benchmark data available for this configuration.
                </div>
            ) : (
                <div>
                    {sections.map((section: MetricSection) => {
                        if (section.charts.length === 0) return null
                        const isCombinedChart = section.charts.length === 1 && section.charts[0].concurrency === -1

                        return (
                            <div key={section.name} className="mb-8">
                                <h3 className="text-2xl font-medium mb-4 text-blue-600">{section.name}</h3>
                                {isCombinedChart ? (
                                    <div className="px-2 mb-4">
                                        <LineChart
                                            data={section.charts[0].data}
                                            title=""
                                            xLabel={benchmarkTypes.find(t => t.key === selectedBenchmarkType)?.label || selectedBenchmarkType}
                                            yLabel={section.yLabel}
                                            height={800}
                                        />
                                    </div>
                                ) : (
                                    <div className="flex flex-wrap -mx-2">
                                        {section.charts.map((chartItem) => (
                                            <div key={chartItem.concurrency} className="w-1/2 px-2 mb-4">
                                                <h4 className="text-lg font-medium mb-2 text-indigo-500 indent-2">
                                                    Concurrency: {chartItem.concurrency}
                                                </h4>
                                                <LineChart
                                                    data={chartItem.data}
                                                    title=""
                                                    xLabel={benchmarkTypes.find(t => t.key === selectedBenchmarkType)?.label || ''}
                                                    yLabel={section.yLabel}
                                                    height={800}
                                                />
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        )
                    })}
                </div>
            )}
        </div>
    )
}
