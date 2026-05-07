<template>
  <div class="charts-wrapper">
    <el-row :gutter="16">
      <el-col
        v-for="metric in selectedMetrics"
        :key="metric"
        :xs="24"
        :sm="24"
        :md="12"
        :lg="12"
        class="chart-col"
      >
        <el-card shadow="hover">
          <v-chart class="chart" :option="getChartOption(metric)" autoresize />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, TitleComponent } from 'echarts/components'
import VChart from 'vue-echarts'

use([CanvasRenderer, BarChart, GridComponent, TooltipComponent, LegendComponent, TitleComponent])

const props = defineProps({
  data: { type: Array, required: true },
  selectedMetrics: { type: Array, required: true },
})

function getChartOption(metric) {
  const xData = props.data.map(d => d._xLabel || d._benchmark_name || d._subdirName || '未知')
  const yData = props.data.map(d => {
    const v = d[metric]
    return typeof v === 'number' ? v : 0
  })

  return {
    title: {
      text: metric,
      left: 'center',
      textStyle: { fontSize: 14 }
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' }
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: xData,
      axisLabel: {
        interval: 0,
        rotate: xData.length > 8 ? 30 : 0,
        fontSize: 11
      }
    },
    yAxis: {
      type: 'value',
      name: metric
    },
    series: [
      {
        data: yData,
        type: 'bar',
        itemStyle: { color: '#409eff', borderRadius: [4, 4, 0, 0] },
        label: {
          show: true,
          position: 'top',
          fontSize: 10,
          formatter: (p) => {
            const v = p.value
            if (typeof v === 'number') {
              return v >= 1000 ? v.toFixed(0) : v.toFixed(2)
            }
            return v
          }
        }
      }
    ]
  }
}
</script>

<style scoped>
.charts-wrapper {
  margin-top: 8px;
}
.chart-col {
  margin-bottom: 16px;
}
.chart {
  width: 100%;
  height: 300px;
}
</style>
