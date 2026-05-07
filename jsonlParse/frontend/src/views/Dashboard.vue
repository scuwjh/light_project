<template>
  <div class="dashboard">
    <!-- 顶部工具栏 -->
    <div class="top-toolbar">
      <div class="toolbar-content">
        <h2 class="page-title">订单数据分析系统</h2>
      </div>
    </div>

    <!-- 主容器：侧边栏 + 内容区 -->
    <div class="main-container">
      <!-- 左侧侧边栏 -->
      <el-aside width="600px" class="sidebar">
        <div class="sidebar-content">
          <!-- 使用折叠面板组织内容 -->
          <el-collapse v-model="activeCollapse" class="sidebar-collapse">
            <!-- 查询配置 -->
            <el-collapse-item name="query" title="查询配置">
              <!-- 高级筛选组件 -->
              <AdvancedFilter ref="advancedFilterRef" @apply="handleAdvancedFilter" />

              <!-- 多级分组组件 -->
              <MultiLevelGroup @apply="handleMultiLevelGroup" @cancel="handleCancelGrouping" />
            </el-collapse-item>
        </el-collapse>
      </div>
    </el-aside>

    <!-- 主内容区 -->
    <el-container class="main-content">
      <el-header height="auto">
        <div class="header-content">
          <!-- 统计信息 -->
          <div v-if="statistics" class="statistics-bar">
            <div class="stat-item">
              <span class="stat-label">订单数:</span>
              <span class="stat-value">{{ statistics.total_orders }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">订单级Badcase:</span>
              <span class="stat-value error">{{ statistics.order_level_badcase_count }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">订单级Badcase率:</span>
              <span class="stat-value">{{ (statistics.order_level_badcase_rate * 100).toFixed(2) }}%</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">上下文数:</span>
              <span class="stat-value">{{ statistics.total_records }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">上下文Badcase:</span>
              <span class="stat-value error">{{ statistics.context_badcase_count }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">上下文Badcase率:</span>
              <span class="stat-value">{{ (statistics.context_badcase_rate * 100).toFixed(2) }}%</span>
            </div>
          </div>
        </div>
      </el-header>

      <el-main>
        <!-- 图表区域 -->
        <el-collapse v-model="activeCharts" class="charts-section" @change="handleCollapseChange">
          <el-collapse-item title="Badcase率趋势（基于当前筛选条件）" name="trend">
            <el-card shadow="hover">
              <template #header>
                <div class="chart-header">
                  <div class="chart-controls">
                    <el-select v-model="trendLevel" style="width: 130px; margin-right: 10px" @change="loadBadcaseTrend">
                      <el-option label="订单级" value="order"></el-option>
                      <el-option label="上下文级" value="context"></el-option>
                    </el-select>
                    <el-radio-group v-model="trendGranularity" @change="loadBadcaseTrend">
                      <el-radio-button value="day">按天</el-radio-button>
                      <el-radio-button value="week">按周</el-radio-button>
                    </el-radio-group>
                  </div>
                </div>
              </template>
              <div ref="trendChart" style="height: 400px"></div>
            </el-card>
          </el-collapse-item>

          <el-collapse-item title="字段分布占比（基于当前筛选条件）" name="distribution" style="margin-top: 10px">
            <el-card shadow="hover">
              <template #header>
                <div class="chart-header">
                  <div class="chart-controls">
                    <el-select v-model="distributionLevel" style="width: 100px; margin-right: 8px" @change="loadFieldDistribution">
                      <el-option label="订单级" value="order"></el-option>
                      <el-option label="上下文级" value="context"></el-option>
                    </el-select>
                    <el-select v-model="distributionField" style="width: 150px" @change="loadFieldDistribution">
                      <el-option label="问题定位" value="问题定位"></el-option>
                      <el-option label="问题类型" value="问题类型"></el-option>
                      <el-option label="阶段" value="stage"></el-option>
                      <el-option label="产品" value="product"></el-option>
                      <el-option label="标注人" value="anno_by"></el-option>
                      <el-option label="ES订单" value="is_es_order"></el-option>
                      <el-option label="AB测试ES回复" value="ab_test_es_reply"></el-option>
                      <el-option label="AB测试奖励" value="ab_test_reward"></el-option>
                      <el-option label="模型ID" value="model_id"></el-option>
                      <el-option label="Badcase" value="is_badcase"></el-option>
                    </el-select>
                  </div>
                </div>
              </template>
              <div ref="distributionChart" style="height: 400px"></div>
            </el-card>
          </el-collapse-item>
        </el-collapse>

        <!-- 表格区域 -->
        <el-card class="table-card" shadow="hover" :key="tableKey">
          <!-- 高级模式 - 多级分组 -->
          <template v-if="isMultiLevelGrouping && multiLevelGroupData.length > 0">
            <!-- 分组值筛选器 -->
            <div class="group-filters" style="margin-bottom: 16px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap;">
              <el-select
                v-model="groupFilter1"
                placeholder="筛选分组1"
                size="small"
                clearable
                filterable
                style="width: 200px"
                @change="filterGroupedData"
              >
                <el-option
                  v-for="value in availableGroup1Values"
                  :key="value"
                  :label="value"
                  :value="value"
                />
              </el-select>

              <el-select
                v-model="groupFilter2"
                placeholder="筛选分组2"
                size="small"
                clearable
                filterable
                style="width: 200px"
                @change="filterGroupedData"
              >
                <el-option
                  v-for="value in dynamicGroup2Values"
                  :key="value"
                  :label="value"
                  :value="value"
                />
              </el-select>

              <el-select
                v-model="groupFilter3"
                placeholder="筛选分组3"
                size="small"
                clearable
                filterable
                style="width: 200px"
                @change="filterGroupedData"
              >
                <el-option
                  v-for="value in dynamicGroup3Values"
                  :key="value"
                  :label="value"
                  :value="value"
                />
              </el-select>

              <el-button
                v-if="groupFilter1 || groupFilter2 || groupFilter3"
                size="small"
                @click="clearGroupFilters"
              >
                清空筛选
              </el-button>
            </div>

            <el-table
              :data="filteredGroupData"
              :row-key="(row) => row.id + '_' + row.order_id + '_' + row.msg_idx + '_' + (row._refresh || '')"
              v-loading="loading"
              :stripe="true"
              :border="true"
              style="width: 100%"
              max-height="600"
              class="multi-level-group-table"
            >
            <el-table-column prop="id" label="ID" width="80"></el-table-column>
            <el-table-column prop="group_level_1" label="分组1" width="150" show-overflow-tooltip></el-table-column>
            <el-table-column prop="group_level_2" label="分组2" width="150" show-overflow-tooltip></el-table-column>
            <el-table-column prop="group_level_3" label="分组3" width="150" show-overflow-tooltip></el-table-column>
            <el-table-column prop="msg_idx" label="消息索引" width="100"></el-table-column>
            <el-table-column prop="order_id" label="订单ID" width="200" show-overflow-tooltip></el-table-column>
            <el-table-column prop="is_badcase" label="Badcase" width="100">
              <template #default="{ row }">
                <el-tag :type="row.is_badcase ? 'danger' : 'success'">
                  {{ row.is_badcase ? '是' : '否' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="问题定位" label="问题定位" width="120"></el-table-column>
            <el-table-column prop="model_id" label="模型ID" width="120"></el-table-column>
            <el-table-column prop="问题类型" label="问题类型" width="180" show-overflow-tooltip>
              <template #default="{ row }">
                <el-tag v-for="(type, index) in row.问题类型" :key="index" size="small" style="margin: 2px">
                  {{ type }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="stage" label="阶段" width="100"></el-table-column>
            <el-table-column prop="product" label="产品" width="100"></el-table-column>
            <el-table-column prop="anno_by" label="标注人" width="120"></el-table-column>
            <el-table-column prop="is_es_order" label="ES订单" width="100">
              <template #default="{ row }">
                <el-tag v-if="row.is_es_order !== undefined && row.is_es_order !== null"
                        :type="row.is_es_order ? 'success' : 'info'" size="small">
                  {{ row.is_es_order ? '是' : '否' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="order_date" label="订单日期" width="120"></el-table-column>
            <el-table-column prop="anno_date" label="标注日期" width="120"></el-table-column>
            <el-table-column prop="ab_test_es_reply" label="AB测试ES回复" width="150" show-overflow-tooltip></el-table-column>
            <el-table-column prop="ab_test_reward" label="AB测试奖励" width="120"></el-table-column>
            <el-table-column prop="备注" label="备注" width="200" show-overflow-tooltip></el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.候选集链接?.link"
                  link
                  type="primary"
                  size="small"
                  @click="openLink(row.候选集链接.link)"
                >
                  候选集
                </el-button>
                <el-button
                  v-if="row.LS链接?.link"
                  link
                  type="primary"
                  size="small"
                  @click="openLink(row.LS链接.link)"
                >
                  LS链接
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          </template>

          <!-- 简单模式 - 非分组 -->
          <el-table
            v-else-if="!groupBy && !isMultiLevelGrouping"
            :key="'table-' + tableKey"
            ref="tableRef"
            :data="records"
            :row-key="(row) => row.id"
            v-loading="loading"
            stripe
            border
            @sort-change="handleSortChange"
            @selection-change="handleSelectionChange"
            style="width: 100%"
            max-height="600"
          >
            <el-table-column type="selection" width="55" :selectable="selectable"></el-table-column>
            <el-table-column prop="id" label="ID" width="80" sortable="custom"></el-table-column>
            <el-table-column prop="order_id" label="订单ID" width="200" show-overflow-tooltip></el-table-column>
            <el-table-column prop="msg_idx" label="消息索引" width="100"></el-table-column>
            <el-table-column prop="is_badcase" label="Badcase" width="100" sortable="custom">
              <template #default="{ row }">
                <el-tag :type="row.is_badcase ? 'danger' : 'success'">
                  {{ row.is_badcase ? '是' : '否' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="问题定位" label="问题定位" width="120"></el-table-column>
            <el-table-column prop="model_id" label="模型ID" width="120"></el-table-column>
            <el-table-column prop="问题类型" label="问题类型" width="180" show-overflow-tooltip>
              <template #default="{ row }">
                <el-tag v-for="(type, index) in row.问题类型" :key="index" size="small" style="margin: 2px">
                  {{ type }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="stage" label="阶段" width="100"></el-table-column>
            <el-table-column prop="product" label="产品" width="100"></el-table-column>
            <el-table-column prop="anno_by" label="标注人" width="120"></el-table-column>
            <el-table-column prop="is_es_order" label="ES订单" width="100">
              <template #default="{ row }">
                <el-tag v-if="row.is_es_order !== undefined && row.is_es_order !== null" :type="row.is_es_order ? 'success' : 'info'" size="small">
                  {{ row.is_es_order ? '是' : '否' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="order_date" label="订单日期" width="120"></el-table-column>
            <el-table-column prop="anno_date" label="标注日期" width="120"></el-table-column>
            <el-table-column prop="ab_test_es_reply" label="AB测试ES回复" width="150" show-overflow-tooltip></el-table-column>
            <el-table-column prop="ab_test_reward" label="AB测试奖励" width="120"></el-table-column>
            <el-table-column prop="备注" label="备注" width="200" show-overflow-tooltip></el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.候选集链接?.link"
                  link
                  type="primary"
                  size="small"
                  @click="openLink(row.候选集链接.link)"
                >
                  候选集
                </el-button>
                <el-button
                  v-if="row.LS链接?.link"
                  link
                  type="primary"
                  size="small"
                  @click="openLink(row.LS链接.link)"
                >
                  LS链接
                </el-button>
              </template>
            </el-table-column>
          </el-table>

          <!-- 分组模式 -->
          <div v-else class="grouped-table">
            <div v-loading="loading">
              <!-- 卡片式分组显示 -->
              <el-card
                v-for="(group, index) in groupedData"
                :key="group.group_value"
                class="group-card"
                shadow="hover"
              >
                <!-- 分组标题 -->
                <template #header>
                  <div class="group-card-header">
                    <div class="group-info">
                      <span class="group-title-text">{{ group.group_value }}</span>
                      <el-tag type="primary" size="small">{{ group.count }} 条记录</el-tag>
                    </div>
                    <el-button
                      text
                      @click="toggleGroupExpand(group.group_value)"
                      size="small"
                    >
                      {{ isGroupExpanded(group.group_value) ? '收起' : '展开' }}
                    </el-button>
                  </div>
                </template>

                <!-- 分组数据表格 -->
                <el-collapse-transition>
                  <div v-show="isGroupExpanded(group.group_value)">
                    <el-table :data="group.records" :row-key="(row) => row.id + '_' + row.order_id + '_' + row.msg_idx + '_' + (row._refresh || '')" stripe border style="width: 100%">
                      <el-table-column prop="id" label="ID" width="80"></el-table-column>
                      <el-table-column prop="msg_idx" label="消息索引" width="100"></el-table-column>
                      <el-table-column prop="order_id" label="订单ID" width="200" show-overflow-tooltip></el-table-column>
                      <el-table-column prop="is_badcase" label="Badcase" width="100">
                        <template #default="{ row }">
                          <el-tag :type="row.is_badcase ? 'danger' : 'success'">
                            {{ row.is_badcase ? '是' : '否' }}
                          </el-tag>
                        </template>
                      </el-table-column>
                      <el-table-column prop="问题定位" label="问题定位" width="120"></el-table-column>
                      <el-table-column prop="model_id" label="模型ID" width="120"></el-table-column>
                      <el-table-column prop="问题类型" label="问题类型" width="180" show-overflow-tooltip>
                        <template #default="{ row }">
                          <el-tag v-for="(type, index) in row.问题类型" :key="index" size="small" style="margin: 2px">
                            {{ type }}
                          </el-tag>
                        </template>
                      </el-table-column>
                      <el-table-column prop="stage" label="阶段" width="100"></el-table-column>
                      <el-table-column prop="product" label="产品" width="100"></el-table-column>
                      <el-table-column prop="anno_by" label="标注人" width="120"></el-table-column>
                      <el-table-column prop="is_es_order" label="ES订单" width="100">
                        <template #default="{ row }">
                          <el-tag v-if="row.is_es_order !== undefined && row.is_es_order !== null"
                                  :type="row.is_es_order ? 'success' : 'info'" size="small">
                            {{ row.is_es_order ? '是' : '否' }}
                          </el-tag>
                        </template>
                      </el-table-column>
                      <el-table-column prop="order_date" label="订单日期" width="120"></el-table-column>
                      <el-table-column prop="anno_date" label="标注日期" width="120"></el-table-column>
                      <el-table-column prop="ab_test_es_reply" label="AB测试ES回复" width="150" show-overflow-tooltip></el-table-column>
                      <el-table-column prop="ab_test_reward" label="AB测试奖励" width="120"></el-table-column>
                      <el-table-column prop="备注" label="备注" width="200" show-overflow-tooltip></el-table-column>
                      <el-table-column label="操作" width="150" fixed="right">
                        <template #default="{ row }">
                          <el-button
                            v-if="row.候选集链接?.link"
                            link
                            type="primary"
                            size="small"
                            @click="openLink(row.候选集链接.link)"
                          >
                            候选集
                          </el-button>
                          <el-button
                            v-if="row.LS链接?.link"
                            link
                            type="primary"
                            size="small"
                            @click="openLink(row.LS链接.link)"
                          >
                            LS链接
                          </el-button>
                        </template>
                      </el-table-column>
                    </el-table>
                  </div>
                </el-collapse-transition>
              </el-card>
            </div>

            <!-- 分组分页控件 -->
            <div class="pagination-container">
              <el-pagination
                v-model:current-page="groupPage"
                v-model:page-size="groupPageSize"
                :page-sizes="[5, 10, 20, 50]"
                :total="totalGroups"
                layout="total, sizes, prev, pager, next, jumper"
                @size-change="handleGroupSizeChange"
                @current-change="handleGroupPageChange"
              />
            </div>
          </div>

          <!-- 分页 - 非简单分组模式都显示（包括多级分组） -->
          <div v-if="!groupBy" class="pagination-container">
            <el-pagination
              v-model:current-page="currentPage"
              v-model:page-size="pageSize"
              :page-sizes="[20, 50, 100, 200]"
              :total="total"
              layout="total, sizes, prev, pager, next, jumper"
              @size-change="handleMultiLevelSizeChange"
              @current-change="handleMultiLevelPageChange"
            />
          </div>

          <!-- 导出按钮 -->
          <div class="export-section">
            <el-button type="success" :icon="Download" :loading="exportLoading" @click="handleExportLSData" :disabled="selectedRecords.size === 0">
              导出LS数据 ({{ selectedRecords.size }}条)
            </el-button>
            <el-button type="info" :icon="Document" @click="handleExportOrderIds" :disabled="selectedRecords.size === 0">
              导出订单ID ({{ selectedRecords.size }}条)
            </el-button>
            <el-button type="info" @click="randomSelectDialogVisible = true" :disabled="total === 0">
              随机选择
            </el-button>
            <el-button type="info" link @click="clearSelection">
              清空选择
            </el-button>
            <span class="selection-tip">已选择 {{ selectedRecords.size }} 条</span>
          </div>

          <!-- 随机选择弹窗 -->
          <el-dialog v-model="randomSelectDialogVisible" title="随机选择数据" width="400px">
            <el-form label-width="100px">
              <el-form-item label="选择数量">
                <el-input-number v-model="randomSelectCount" :min="1" :max="total" :step="10"></el-input-number>
                <span style="margin-left: 10px">/ 共 {{ total }} 条</span>
              </el-form-item>
            </el-form>
            <template #footer>
              <el-button @click="randomSelectDialogVisible = false">取消</el-button>
              <el-button type="primary" @click="handleRandomSelect">确定</el-button>
            </template>
          </el-dialog>

          <!-- 源文件信息显示 -->
          <div class="source-file-info">
            <el-divider />
            <div class="source-file-content">
              <div class="source-file-title">
                <el-icon><Document /></el-icon>
                <span>数据来源: order_check_results.jsonl</span>
              </div>
              <div class="source-file-details">
                <span class="file-info-item">
                  <el-icon><Clock /></el-icon>
                  更新时间: {{ sourceFileInfo.modified || '未知' }}
                </span>
                <span class="file-info-item">
                  <el-icon><Document /></el-icon>
                  记录数: {{ total }} 条
                </span>
                <span class="file-info-item">
                  <el-icon><Size /></el-icon>
                  文件大小: {{ sourceFileInfo.size_formatted || '未知' }}
                </span>
              </div>
            </div>
          </div>
        </el-card>
      </el-main>
    </el-container>
    </div><!-- 关闭 main-container -->
  </div><!-- 关闭 dashboard -->
</template>

<script setup>
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Document, Clock, Download, Link, Search, Refresh, Setting, FolderOpened } from '@element-plus/icons-vue'
import * as echarts from 'echarts'
import { recordAPI } from '../api/record'
import AdvancedFilter from '../components/AdvancedFilter.vue'
import MultiLevelGroup from '../components/MultiLevelGroup.vue'

const records = ref([])
const statistics = ref(null)
const loading = ref(false)
const tableKey = ref(0)  // 用于强制刷新表格
const exportLoading = ref(false)  // 导出加载状态
const selectedRecords = ref(new Set())  // 选中的记录ID集合
const selectedRecordsData = ref([])  // 选中的完整记录数据
const randomSelectDialogVisible = ref(false)  // 随机选择弹窗显示
const randomSelectCount = ref(100)  // 随机选择的数量
const tableRef = ref(null)  // 表格引用
const currentPageSelectedIds = ref(new Set())  // 当前页选中的记录ID集合
let isUpdatingSelection = false  // 标志位：是否正在更新选中状态

// 监听 records 变化，恢复当前页表格选中状态
watch(records, (newRecords) => {
  if (newRecords.length > 0 && tableRef.value && !isUpdatingSelection) {
    // 标记正在恢复选中状态，跳过 handleSelectionChange
    isUpdatingSelection = true

    // 延迟恢复选中状态，等待 DOM 更新
    nextTick(() => {
      newRecords.forEach(row => {
        if (selectedRecords.value.has(row.id)) {
          tableRef.value.toggleRowSelection(row, true)
        }
      })

      // 更新当前页选中状态
      const newPageSelectedIds = new Set()
      newRecords.forEach(row => {
        if (selectedRecords.value.has(row.id)) {
          newPageSelectedIds.add(row.id)
        }
      })
      currentPageSelectedIds.value = newPageSelectedIds

      // 恢复完成后重置标志位
      setTimeout(() => {
        isUpdatingSelection = false
      }, 100)
    })
  }
}, { deep: false })

// 源文件信息
const sourceFileInfo = ref({
  modified: null,
  size_formatted: null,
  record_count: 0
})
// 图表折叠面板状态 - 默认折叠
const activeCharts = ref([])

// Collapse state - 默认展开查询配置
const activeCollapse = ref(['query'])

// 查询模式 - 简单或高级
const queryMode = ref('simple')

// 简单模式 - 分组相关
const groupBy = ref('')
const groupedData = ref([])
const expandedGroups = ref([])
const groupPage = ref(1)  // 分组的页码
const groupPageSize = ref(10)  // 每页显示多少个分组
const totalGroups = ref(0)  // 总分组数

// 分组展开/收起控制
const toggleGroupExpand = (groupValue) => {
  const index = expandedGroups.value.indexOf(groupValue)
  if (index > -1) {
    expandedGroups.value.splice(index, 1)
  } else {
    expandedGroups.value.push(groupValue)
  }
}

const isGroupExpanded = (groupValue) => {
  return expandedGroups.value.includes(groupValue)
}

// 高级模式 - 多级分组数据
const multiLevelGroupData = ref([])
const isMultiLevelGrouping = ref(false)
const currentGroupConfig = ref(null) // 保存当前的分组配置

// 分组值筛选
const groupFilter1 = ref('')
const groupFilter2 = ref('')
const groupFilter3 = ref('')
const filteredGroupData = ref([])
const availableGroup1Values = ref([])
const availableGroup2Values = ref([])
const availableGroup3Values = ref([])

// Pagination
const currentPage = ref(1)
const pageSize = ref(50)
const total = ref(0)

// Filters
const filters = ref({
  is_badcase: null,
  问题定位: '',
  model_id: '',
  stage: '',
  product: '',
  anno_by: '',
  order_date_range: [],  // 订单日期范围
  anno_date_range: [],    // 标注日期范围
  search: '',
  msg_idx: '',
  is_es_order: null,
  ab_test_es_reply: '',
  ab_test_reward: '',
  备注: ''
})

// Sorting
const sortBy = ref('id')
const sortOrder = ref('desc')

// Chart refs and trend data
const trendChart = ref(null)
const trendDateRange = ref(null)
const trendGranularity = ref('day')
const trendLevel = ref('order')
const trendData = ref(null)
let trendChartInstance = null  // ECharts 实例

// Field distribution chart
const distributionChart = ref(null)
const distributionLevel = ref('context')  // 默认为上下文级
const distributionField = ref('问题定位')
const distributionData = ref(null)
let distributionChartInstance = null  // ECharts 实例

// Advanced filter tracking for trend chart
const isAdvancedMode = ref(false)
const advancedFilterConfig = ref(null)
const advancedFilterRef = ref(null) // Ref to AdvancedFilter component

// Fetch records
const fetchRecords = async () => {
  loading.value = true
  try {
    // Check if we're in advanced mode
    if (isAdvancedMode.value && advancedFilterConfig.value) {
      console.log('[fetchRecords] Using advanced filter API', advancedFilterConfig.value)
      // Use advanced filter API
      const requestData = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic,
        page: currentPage.value,
        page_size: pageSize.value,
        sort_by: sortBy.value,
        sort_order: sortOrder.value
      }

      const response = await recordAPI.advancedFilter(requestData)
      records.value = response.data
      total.value = response.total
      console.log('[fetchRecords] Advanced filter returned:', response.total, 'records')
    } else {
      console.log('[fetchRecords] Using simple filter API')
      // Use simple filter API
      const params = {
        page: currentPage.value,
        page_size: pageSize.value,
        sort_by: sortBy.value,
        sort_order: sortOrder.value,
        ...filters.value
      }

      // Handle date range filters
      if (params.order_date_range && params.order_date_range.length === 2) {
        params.order_date_start = params.order_date_range[0]
        params.order_date_end = params.order_date_range[1]
      }
      delete params.order_date_range

      if (params.anno_date_range && params.anno_date_range.length === 2) {
        params.anno_date_start = params.anno_date_range[0]
        params.anno_date_end = params.anno_date_range[1]
      }
      delete params.anno_date_range

      // Remove empty values
      Object.keys(params).forEach(key => {
        if (params[key] === '' || params[key] === null || (Array.isArray(params[key]) && params[key].length === 0)) {
          delete params[key]
        }
      })

      const response = await recordAPI.getRecords(params)
      records.value = response.data
      total.value = response.total
    }
  } catch (error) {
    console.error('Failed to fetch records:', error)
  } finally {
    loading.value = false
  }
}

// Fetch grouped records
const fetchGroupedRecords = async () => {
  loading.value = true
  try {
    const params = {
      group_by: groupBy.value,
      sort_by: sortBy.value,
      sort_order: sortOrder.value,
      page: groupPage.value,
      page_size: groupPageSize.value,
      records_per_group: 50,  // 每个分组最多显示50条记录
      ...filters.value
    }

    // Add file filter if a file is selected    // Handle date range filters
    if (params.order_date_range && params.order_date_range.length === 2) {
      params.order_date_start = params.order_date_range[0]
      params.order_date_end = params.order_date_range[1]
    }
    delete params.order_date_range

    if (params.anno_date_range && params.anno_date_range.length === 2) {
      params.anno_date_start = params.anno_date_range[0]
      params.anno_date_end = params.anno_date_range[1]
    }
    delete params.anno_date_range

    // Remove empty values
    Object.keys(params).forEach(key => {
      if (params[key] === '' || params[key] === null || (Array.isArray(params[key]) && params[key].length === 0)) {
        delete params[key]
      }
    })

    const response = await recordAPI.getGroupedRecords(params)
    groupedData.value = response.groups
    totalGroups.value = response.total_groups  // 更新总分组数
    // 默认展开第一个分组
    if (groupedData.value.length > 0) {
      expandedGroups.value = [groupedData.value[0].group_value]
    }
  } catch (error) {
    console.error('Failed to fetch grouped records:', error)
  } finally {
    loading.value = false
  }
}

// 分组分页处理函数
const handleGroupPageChange = (page) => {
  groupPage.value = page
  fetchGroupedRecords()
}

const handleGroupSizeChange = (size) => {
  groupPageSize.value = size
  groupPage.value = 1  // 重置到第一页
  fetchGroupedRecords()
}

// Fetch statistics
const fetchStatistics = async () => {
  try {
    let response

    // Check if using advanced filter mode
    if (isAdvancedMode.value && advancedFilterConfig.value) {
      // Use advanced filter API
      response = await recordAPI.getStatisticsAdvanced(advancedFilterConfig.value)
    } else {
      // Use simple filter API
      response = await recordAPI.getStatistics()
    }

    statistics.value = response
    // 自动加载图表（折叠面板展开时会自动渲染）
    if (!isMultiLevelGrouping.value) {
      await nextTick()
      loadBadcaseTrend()
      loadFieldDistribution()
    }
  } catch (error) {
    console.error('Failed to fetch statistics:', error)
  }
}

// Handle group change
const handleGroupChange = () => {
  if (groupBy.value) {
    fetchGroupedRecords()
  } else {
    fetchRecords()
  }
}

// Apply filters
const applyFilters = () => {
  currentPage.value = 1
  // Reset advanced mode when using simple filters
  isAdvancedMode.value = false
  advancedFilterConfig.value = null

  // 清空之前选择的数据
  selectedRecords.value.clear()
  selectedRecordsData.value = []
  currentPageSelectedIds.value.clear()
  // 清除表格的选中状态
  if (tableRef.value) {
    tableRef.value.clearSelection()
  }

  if (groupBy.value) {
    fetchGroupedRecords()
  } else {
    fetchRecords()
  }

  // Update statistics with simple filters
  fetchStatistics()

  // Update charts with new filter conditions
  loadBadcaseTrend()
  loadFieldDistribution()
}

// Format file size
const formatSize = (bytes) => {
  if (bytes === 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

// Format datetime
const formatDateTime = (isoString) => {
  if (!isoString) return ''
  try {
    const date = new Date(isoString)
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit'
    })
  } catch (e) {
    return isoString
  }
}

// Handle file change (custom upload with progress)
const handleFileChange = async (file) => {
  const rawFile = file.raw

  // Validate file type
  const isJSONL = rawFile.name.endsWith('.jsonl') || rawFile.name.includes('.jsonl.')
  if (!isJSONL) {
    ElMessage.error('只能上传 JSONL 文件')
    return
  }

  // Validate file size (100MB max)
  const maxSize = 100 * 1024 * 1024
  if (rawFile.size > maxSize) {
    ElMessage.error('文件大小不能超过 100MB')
    return
  }

  // Reset upload state
  uploading.value = true
  uploadPercentage.value = 0
  uploadedSize.value = '0 B'
  totalSize.value = formatSize(rawFile.size)
  uploadSpeed.value = ''
  uploadStatus.value = ''
  lastUploadTime.value = Date.now()
  lastUploadSize.value = 0

  try {
    const response = await recordAPI.uploadFile(rawFile, (event) => {
      // Update progress
      uploadPercentage.value = event.percentage
      uploadedSize.value = formatSize(event.loaded)

      // Calculate upload speed
      const now = Date.now()
      const timeDiff = (now - lastUploadTime.value) / 1000
      if (timeDiff > 0.5) {  // Update every 0.5 seconds
        const sizeDiff = event.loaded - lastUploadSize.value
        const speed = sizeDiff / timeDiff
        uploadSpeed.value = `${formatSize(speed)}/s`
        lastUploadTime.value = now
        lastUploadSize.value = event.loaded
      }
    })

    uploadStatus.value = 'success'
    ElMessage.success(`成功导入 ${response.records_count} 条记录`)

    // Refresh file list and data
    if (fileManagerRef.value) {
      await fileManagerRef.value.refreshFiles()
    }
    await fetchRecords()
    await fetchStatistics()
  } catch (error) {
    uploadStatus.value = 'exception'
    ElMessage.error('上传失败: ' + (error.message || '未知错误'))
  } finally {
    // Keep progress visible for 2 seconds after completion
    setTimeout(() => {
      uploading.value = false
      uploadPercentage.value = 0
    }, 2000)
  }
}

// Handle upload success
const handleUploadSuccess = (response) => {
  ElMessage.success(`成功导入 ${response.records_count} 条记录`)

  // Refresh file list
  if (fileManagerRef.value) {
    fileManagerRef.value.refreshFiles()
  }

  // Refresh data
  if (groupBy.value) {
    fetchGroupedRecords()
  } else {
    fetchRecords()
  }
  fetchStatistics()
}

// Handle file selected
const handleFileSelected = (filename) => {  currentPage.value = 1

  // Reload data based on current mode and grouping
  if (queryMode.value === 'simple') {
    if (groupBy.value) {
      fetchGroupedRecords()
    } else {
      fetchRecords()
    }
  } else {
    // Advanced mode - reload current data
    if (isMultiLevelGrouping.value && currentGroupConfig.value) {
      handleMultiLevelGroup(currentGroupConfig.value)
    } else {
      fetchRecords()
    }
  }
  fetchStatistics()

  ElMessage.success(filename ? `已切换到文件: ${filename}` : '已切换到全部文件')
}

// Handle file deleted
const handleFileDeleted = (filename) => {
  // Reload data
  if (queryMode.value === 'simple') {
    if (groupBy.value) {
      fetchGroupedRecords()
    } else {
      fetchRecords()
    }
  } else {
    if (isMultiLevelGrouping.value && currentGroupConfig.value) {
      handleMultiLevelGroup(currentGroupConfig.value)
    } else {
      fetchRecords()
    }
  }
  fetchStatistics()
}

// Handle upload error
const handleUploadError = () => {
  ElMessage.error('上传失败')
}

// Before upload
const beforeUpload = (file) => {
  const isJSONL = file.name.endsWith('.jsonl') || file.name.includes('.jsonl.')
  if (!isJSONL) {
    ElMessage.error('只能上传 JSONL 文件')
    return false
  }
  const isLt100M = file.size / 1024 / 1024 < 100
  if (!isLt100M) {
    ElMessage.error('文件大小不能超过 100MB')
    return false
  }
  return true
}

// Handle page change
const handlePageChange = (page) => {
  console.log('[Pagination] Page changed to:', page, 'Advanced mode:', isAdvancedMode.value)
  currentPage.value = page
  fetchRecords()
}

// Handle page size change
const handleSizeChange = (size) => {
  pageSize.value = size
  currentPage.value = 1
  fetchRecords()
}

// Handle sort change
const handleSortChange = ({ prop, order }) => {
  if (order) {
    sortBy.value = prop
    sortOrder.value = order === 'ascending' ? 'asc' : 'desc'
  } else {
    sortBy.value = 'id'
    sortOrder.value = 'desc'
  }
  fetchRecords()
}

// Reset filters
const resetFilters = () => {
  filters.value = {
    is_badcase: null,
    问题定位: '',
    model_id: '',
    stage: '',
    product: '',
    anno_by: '',
    order_date: '',
    search: ''
  }
  currentPage.value = 1
  if (groupBy.value) {
    fetchGroupedRecords()
  } else {
    fetchRecords()
  }
}

// Open link
const openLink = (url) => {
  window.open(url, '_blank')
}

// Handle mode change
const handleModeChange = () => {
  // Reset when switching modes
  groupBy.value = ''
  groupedData.value = []
  isMultiLevelGrouping.value = false
  multiLevelGroupData.value = []
  fetchRecords()
}

// ========== Filter Preset & URL Synchronization ==========

// Save current filter state to preset and update URL (auto-save for URL sync)
const saveFilterPresetAndUpdateURL = async (filterConfig, groupConfig = null) => {
  try {
    // Build the filter preset configuration
    const presetConfig = {
      is_auto_save: true,  // 标记为自动保存，不显示在预设列表中
      filterConfig: filterConfig || advancedFilterConfig.value,
      groupConfig: groupConfig || currentGroupConfig.value,
      trendGranularity: trendGranularity.value,
      trendLevel: trendLevel.value,
      distributionLevel: distributionLevel.value,
      distributionField: distributionField.value
    }

    // Save to backend and get preset ID
    const response = await recordAPI.saveFilterPreset(presetConfig)
    const presetId = response.id

    // Update browser URL with preset ID
    const url = new URL(window.location.href)
    url.searchParams.set('filter', presetId)
    window.history.pushState({}, '', url)

    console.log(`Filter preset saved with ID: ${presetId}`)
  } catch (error) {
    console.error('Failed to save filter preset:', error)
  }
}

// Load filter preset from URL parameter
const loadFilterPresetFromURL = async () => {
  const urlParams = new URLSearchParams(window.location.search)
  const presetId = urlParams.get('filter')

  if (!presetId) {
    return false
  }

  try {
    const response = await recordAPI.loadFilterPreset(presetId)
    const config = response.config

    // Restore chart configuration first (before applying filters/grouping)
    if (config.trendGranularity) {
      trendGranularity.value = config.trendGranularity
    }
    if (config.trendLevel) {
      trendLevel.value = config.trendLevel
    }
    if (config.distributionLevel) {
      distributionLevel.value = config.distributionLevel
    }
    if (config.distributionField) {
      distributionField.value = config.distributionField
    }

    // Restore filter and grouping configuration
    if (config.filterConfig) {
      advancedFilterConfig.value = config.filterConfig
      isAdvancedMode.value = true

      // Update AdvancedFilter component UI to display the restored conditions
      if (advancedFilterRef.value) {
        advancedFilterRef.value.loadFilterConfig(config.filterConfig)
      }
    }

    if (config.groupConfig) {
      currentGroupConfig.value = config.groupConfig
      isMultiLevelGrouping.value = true  // Set grouping flag BEFORE calling functions
    }

    // Now apply the filter and grouping (this will trigger chart loads with correct state)
    if (config.filterConfig && config.groupConfig) {
      // Both filter and grouping - call handleMultiLevelGroup which applies both
      await handleMultiLevelGroup(config.groupConfig)
    } else if (config.groupConfig) {
      // Only grouping
      await handleMultiLevelGroup(config.groupConfig)
    } else if (config.filterConfig) {
      // Only filter
      await handleAdvancedFilter(config.filterConfig)
    }

    ElMessage.success('已从URL加载筛选配置')
    return true
  } catch (error) {
    console.error('Failed to load filter preset from URL:', error)
    ElMessage.warning('无法加载URL中的筛选配置')
    return false
  }
}

// ========== End Filter Preset & URL Synchronization ==========

// Handle advanced filter
const handleAdvancedFilter = async (filterConfig) => {
  loading.value = true
  currentPage.value = 1

  // 【关键修复】重置分组状态，确保进入表格视图
  groupBy.value = null
  isMultiLevelGrouping.value = false

  // 【关键修复】更新 tableKey 强制组件重绘
  tableKey.value = Date.now()

  // 清空之前选择的数据
  selectedRecords.value.clear()
  selectedRecordsData.value = []
  currentPageSelectedIds.value.clear()
  // 清除表格的选中状态
  if (tableRef.value) {
    tableRef.value.clearSelection()
  }

  try {
    console.log('[handleAdvancedFilter] filterConfig:', JSON.stringify(filterConfig))
    const requestData = {
      conditions: filterConfig.conditions,
      logic: filterConfig.logic,
      page: currentPage.value,
      page_size: pageSize.value,
      sort_by: sortBy.value,
      sort_order: sortOrder.value
    }
    console.log('[handleAdvancedFilter] requestData:', JSON.stringify(requestData))

    const response = await recordAPI.advancedFilter(requestData)
    console.log('[handleAdvancedFilter] response.total:', response.total)
    console.log('[handleAdvancedFilter] response.data.length:', response.data?.length)

    // 使用深拷贝确保所有属性都是响应式的
    const newData = response.data.map(item => JSON.parse(JSON.stringify(item)))
    newData.forEach(item => {
      item._refresh = Date.now()
    })

    // 赋值逻辑
    records.value = []
    total.value = response.total

    // 使用 setTimeout 确保 Vue 检测到数组变化
    setTimeout(() => {
      records.value = newData
      console.log('[handleAdvancedFilter] Data refreshed, records count:', records.value.length)
    }, 10)

    // Save advanced filter config for trend chart
    isAdvancedMode.value = true
    advancedFilterConfig.value = {
      conditions: filterConfig.conditions,
      logic: filterConfig.logic
    }

    // Update statistics with advanced filter
    fetchStatistics()

    // Update charts
    loadBadcaseTrend()
    loadFieldDistribution()

    // Save filter preset and update URL
    await saveFilterPresetAndUpdateURL(filterConfig)

    ElMessage.success(`筛选成功，找到 ${response.total} 条记录`)
  } catch (error) {
    console.error('Advanced filter failed:', error)
    ElMessage.error('高级筛选失败')
  } finally {
    // 稍微延迟关闭 loading 以配合 setTimeout 的数据渲染
    setTimeout(() => {
      loading.value = false
    }, 20)
  }
}

// Handle multi-level grouping
const handleMultiLevelGroup = async (groupConfig) => {
  console.log('=== handleMultiLevelGroup START ===')
  console.log('groupConfig:', groupConfig)
  console.log('isAdvancedMode:', isAdvancedMode.value)
  console.log('advancedFilterConfig:', advancedFilterConfig.value)

  loading.value = true
  isMultiLevelGrouping.value = true
  currentGroupConfig.value = groupConfig // 保存分组配置
  currentPage.value = 1 // 重置页码

  console.log('Set isMultiLevelGrouping = true')

  try {
    const requestData = {
      group_configs: groupConfig.group_configs,
      page: currentPage.value,
      page_size: pageSize.value
    }

    // Add file filter if a file is selected    // 如果有高级筛选条件，传递给后端
    if (advancedFilterConfig.value && advancedFilterConfig.value.conditions && advancedFilterConfig.value.conditions.length > 0) {
      requestData.filters = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic || 'and'
      }
    }

    const response = await recordAPI.multiLevelGroup(requestData)

    multiLevelGroupData.value = response.data
    total.value = response.total

    // 使用后端返回的所有分组值（而非仅当前页数据）
    if (response.available_values) {
      availableGroup1Values.value = response.available_values.level_1 || []
      availableGroup2Values.value = response.available_values.level_2 || []
      availableGroup3Values.value = response.available_values.level_3 || []
    } else {
      // 兼容旧版本：从当前页数据中提取
      const level1Values = new Set()
      const level2Values = new Set()
      const level3Values = new Set()

      response.data.forEach(record => {
        if (record.group_level_1) level1Values.add(record.group_level_1)
        if (record.group_level_2) level2Values.add(record.group_level_2)
        if (record.group_level_3) level3Values.add(record.group_level_3)
      })

      availableGroup1Values.value = Array.from(level1Values).sort()
      availableGroup2Values.value = Array.from(level2Values).sort()
      availableGroup3Values.value = Array.from(level3Values).sort()
    }

    // 初始化筛选后的数据
    filteredGroupData.value = response.data

    // 加载统计信息
    await fetchStatistics()

    // 重新加载趋势图以显示分组趋势线
    await loadBadcaseTrend()
    await loadFieldDistribution()

    // 保存分组配置到 preset 并更新 URL
    await saveFilterPresetAndUpdateURL(advancedFilterConfig.value, groupConfig)

    ElMessage.success(`多级分组成功，共 ${response.total} 条记录`)
  } catch (error) {
    console.error('Multi-level grouping failed:', error)
    ElMessage.error('多级分组失败')
  } finally {
    loading.value = false
  }
}

// Handle cancel grouping
const handleCancelGrouping = () => {
  isMultiLevelGrouping.value = false
  multiLevelGroupData.value = []
  currentGroupConfig.value = null
  // 清空分组筛选
  groupFilter1.value = ''
  groupFilter2.value = ''
  groupFilter3.value = ''
  filteredGroupData.value = []
  availableGroup1Values.value = []
  availableGroup2Values.value = []
  availableGroup3Values.value = []

  // 重新加载趋势图以恢复到单条折线
  loadBadcaseTrend()

  fetchRecords()
}

// 筛选分组数据 - 重新请求后端,而不是在前端筛选
const filterGroupedData = async () => {
  if (!currentGroupConfig.value) return

  loading.value = true
  currentPage.value = 1 // 重置页码

  try {
    const requestData = {
      group_configs: currentGroupConfig.value.group_configs,
      page: currentPage.value,
      page_size: pageSize.value
    }

    // 添加高级筛选条件
    if (advancedFilterConfig.value && advancedFilterConfig.value.conditions && advancedFilterConfig.value.conditions.length > 0) {
      requestData.filters = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic || 'and'
      }
    }

    // 添加分组字段筛选条件
    const groupFilters = []
    if (groupFilter1.value) {
      const field = currentGroupConfig.value.group_configs[0]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter1.value
        })
      }
    }
    if (groupFilter2.value) {
      const field = currentGroupConfig.value.group_configs[1]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter2.value
        })
      }
    }
    if (groupFilter3.value) {
      const field = currentGroupConfig.value.group_configs[2]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter3.value
        })
      }
    }

    // 合并筛选条件
    if (groupFilters.length > 0) {
      if (!requestData.filters) {
        requestData.filters = { conditions: [], logic: 'and' }
      }
      requestData.filters.conditions = [
        ...requestData.filters.conditions,
        ...groupFilters
      ]
    }

    const response = await recordAPI.multiLevelGroup(requestData)

    multiLevelGroupData.value = response.data
    filteredGroupData.value = response.data
    total.value = response.total

    // 更新可用的分组值（使用后端返回的所有分组值）
    if (response.available_values) {
      availableGroup1Values.value = response.available_values.level_1 || []
      availableGroup2Values.value = response.available_values.level_2 || []
      availableGroup3Values.value = response.available_values.level_3 || []
    }

  } catch (error) {
    console.error('Filter grouped data failed:', error)
    ElMessage.error('筛选分组数据失败')
  } finally {
    loading.value = false
  }
}

// 动态计算可用的分组2值（基于筛选分组1）
const dynamicGroup2Values = computed(() => {
  // 直接使用后端返回的available_values，它已经包含了所有筛选后的可用值
  return availableGroup2Values.value
})

// 动态计算可用的分组3值（基于筛选分组1和2）
const dynamicGroup3Values = computed(() => {
  // 直接使用后端返回的available_values，它已经包含了所有筛选后的可用值
  return availableGroup3Values.value
})

// 清空分组筛选
const clearGroupFilters = async () => {
  if (!currentGroupConfig.value) return

  // 清空筛选值
  groupFilter1.value = ''
  groupFilter2.value = ''
  groupFilter3.value = ''

  // 重置页码
  currentPage.value = 1
  loading.value = true

  try {
    // 重新请求初始的分组数据（不带分组筛选条件）
    const requestData = {
      group_configs: currentGroupConfig.value.group_configs,
      page: currentPage.value,
      page_size: pageSize.value
    }

    // 只添加高级筛选条件（如果有）
    if (advancedFilterConfig.value && advancedFilterConfig.value.conditions && advancedFilterConfig.value.conditions.length > 0) {
      requestData.filters = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic || 'and'
      }
    }

    const response = await recordAPI.multiLevelGroup(requestData)

    multiLevelGroupData.value = response.data
    filteredGroupData.value = response.data
    total.value = response.total

    // 更新可用的分组值
    if (response.available_values) {
      availableGroup1Values.value = response.available_values.level_1 || []
      availableGroup2Values.value = response.available_values.level_2 || []
      availableGroup3Values.value = response.available_values.level_3 || []
    }
  } catch (error) {
    console.error('Clear group filters failed:', error)
    ElMessage.error('清空筛选失败')
  } finally {
    loading.value = false
  }
}

// 多级分组模式下的分页处理
const handleMultiLevelPageChange = async (page) => {
  if (!isMultiLevelGrouping.value || !currentGroupConfig.value) {
    handlePageChange(page)
    return
  }

  currentPage.value = page
  loading.value = true

  try {
    const requestData = {
      group_configs: currentGroupConfig.value.group_configs,
      page: currentPage.value,
      page_size: pageSize.value
    }

    // 添加高级筛选条件
    if (advancedFilterConfig.value && advancedFilterConfig.value.conditions && advancedFilterConfig.value.conditions.length > 0) {
      requestData.filters = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic || 'and'
      }
    }

    // 添加分组字段筛选条件
    const groupFilters = []
    if (groupFilter1.value) {
      const field = currentGroupConfig.value.group_configs[0]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter1.value
        })
      }
    }
    if (groupFilter2.value) {
      const field = currentGroupConfig.value.group_configs[1]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter2.value
        })
      }
    }
    if (groupFilter3.value) {
      const field = currentGroupConfig.value.group_configs[2]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter3.value
        })
      }
    }

    // 合并筛选条件
    if (groupFilters.length > 0) {
      if (!requestData.filters) {
        requestData.filters = { conditions: [], logic: 'and' }
      }
      requestData.filters.conditions = [
        ...requestData.filters.conditions,
        ...groupFilters
      ]
    }

    const response = await recordAPI.multiLevelGroup(requestData)

    multiLevelGroupData.value = response.data
    total.value = response.total

    // 更新筛选后的数据（重要：用于表格显示）
    filteredGroupData.value = response.data

    // 更新可用的分组值（使用后端返回的所有分组值）
    if (response.available_values) {
      availableGroup1Values.value = response.available_values.level_1 || []
      availableGroup2Values.value = response.available_values.level_2 || []
      availableGroup3Values.value = response.available_values.level_3 || []
    }
  } catch (error) {
    console.error('Multi-level grouping pagination failed:', error)
    ElMessage.error('分页失败')
  } finally {
    loading.value = false
  }
}

// 多级分组模式下的页大小变更处理
const handleMultiLevelSizeChange = async (size) => {
  if (!isMultiLevelGrouping.value || !currentGroupConfig.value) {
    handleSizeChange(size)
    return
  }

  pageSize.value = size
  currentPage.value = 1
  loading.value = true

  try {
    const requestData = {
      group_configs: currentGroupConfig.value.group_configs,
      page: currentPage.value,
      page_size: pageSize.value
    }

    // 添加高级筛选条件
    if (advancedFilterConfig.value && advancedFilterConfig.value.conditions && advancedFilterConfig.value.conditions.length > 0) {
      requestData.filters = {
        conditions: advancedFilterConfig.value.conditions,
        logic: advancedFilterConfig.value.logic || 'and'
      }
    }

    // 添加分组字段筛选条件
    const groupFilters = []
    if (groupFilter1.value) {
      const field = currentGroupConfig.value.group_configs[0]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter1.value
        })
      }
    }
    if (groupFilter2.value) {
      const field = currentGroupConfig.value.group_configs[1]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter2.value
        })
      }
    }
    if (groupFilter3.value) {
      const field = currentGroupConfig.value.group_configs[2]?.field
      if (field) {
        groupFilters.push({
          field: field,
          operator: 'equals',
          value: groupFilter3.value
        })
      }
    }

    // 合并筛选条件
    if (groupFilters.length > 0) {
      if (!requestData.filters) {
        requestData.filters = { conditions: [], logic: 'and' }
      }
      requestData.filters.conditions = [
        ...requestData.filters.conditions,
        ...groupFilters
      ]
    }

    const response = await recordAPI.multiLevelGroup(requestData)

    multiLevelGroupData.value = response.data
    total.value = response.total

    // 更新筛选后的数据（重要：用于表格显示）
    filteredGroupData.value = response.data

    // 更新可用的分组值（使用后端返回的所有分组值）
    if (response.available_values) {
      availableGroup1Values.value = response.available_values.level_1 || []
      availableGroup2Values.value = response.available_values.level_2 || []
      availableGroup3Values.value = response.available_values.level_3 || []
    }
  } catch (error) {
    console.error('Multi-level grouping size change failed:', error)
    ElMessage.error('修改每页条数失败')
  } finally {
    loading.value = false
  }
}

// Load and render badcase trend chart
const loadBadcaseTrend = async () => {
  console.log('=== loadBadcaseTrend START ===')
  console.log('isAdvancedMode:', isAdvancedMode.value)
  console.log('isMultiLevelGrouping:', isMultiLevelGrouping.value)
  console.log('currentGroupConfig:', currentGroupConfig.value)

  try {
    let response

    // Check if using advanced filter mode
    if (isAdvancedMode.value && advancedFilterConfig.value) {
      console.log('Using advanced filter API')
      // Use advanced filter API
      const params = {
        granularity: trendGranularity.value,
        level: trendLevel.value
      }

      // Add grouping field if multi-level grouping is active
      if (isMultiLevelGrouping.value && currentGroupConfig.value?.group_configs?.length > 0) {
        params.group_by = currentGroupConfig.value.group_configs[0].field
        console.log('Adding group_by parameter:', params.group_by)
      } else {
        console.log('NOT adding group_by (isMultiLevelGrouping:', isMultiLevelGrouping.value, ', hasGroupConfig:', !!currentGroupConfig.value?.group_configs?.length, ')')
      }

      console.log('API params:', params)
      response = await recordAPI.getBadcaseTrendAdvanced(params, advancedFilterConfig.value)
    } else {
      // Use simple filter API
      const params = {
        granularity: trendGranularity.value,
        level: trendLevel.value,
        ...filters.value
      }

      // Add grouping field if multi-level grouping is active
      if (isMultiLevelGrouping.value && currentGroupConfig.value?.group_configs?.length > 0) {
        params.group_by = currentGroupConfig.value.group_configs[0].field
      }

      // Add file filter if a file is selected      // Handle date range filters
      if (params.order_date_range && params.order_date_range.length === 2) {
        params.order_date_start = params.order_date_range[0]
        params.order_date_end = params.order_date_range[1]
      }
      delete params.order_date_range

      if (params.anno_date_range && params.anno_date_range.length === 2) {
        params.anno_date_start = params.anno_date_range[0]
        params.anno_date_end = params.anno_date_range[1]
      }
      delete params.anno_date_range

      // Remove empty values
      Object.keys(params).forEach(key => {
        if (params[key] === '' || params[key] === null || (Array.isArray(params[key]) && params[key].length === 0)) {
          delete params[key]
        }
      })

      response = await recordAPI.getBadcaseTrend(params)
    }

    console.log('=== Badcase Trend API Response ===')
    console.log('isMultiLevelGrouping:', isMultiLevelGrouping.value)
    console.log('currentGroupConfig:', currentGroupConfig.value)
    console.log('Response grouped:', response.grouped)
    console.log('Response series count:', response.series ? response.series.length : 0)
    if (response.series) {
      console.log('Series group values:', response.series.map(s => s.group_value))
    }
    console.log('Full response:', response)

    trendData.value = response
    await nextTick()
    renderTrendChart()
  } catch (error) {
    ElMessage.error('加载趋势数据失败')
    console.error('Failed to load badcase trend:', error)
  }
}

// Render trend chart
const renderTrendChart = () => {
  if (!trendData.value || !trendChart.value) return

  console.log('=== Rendering Trend Chart ===')
  console.log('trendData.value.grouped:', trendData.value.grouped)
  console.log('trendData.value.series:', trendData.value.series ? trendData.value.series.length : 0)

  // 获取或初始化图表实例
  trendChartInstance = echarts.getInstanceByDom(trendChart.value)
  if (!trendChartInstance) {
    trendChartInstance = echarts.init(trendChart.value)
  }
  const chart = trendChartInstance

  // 清空图表，确保旧的系列数据被完全移除
  chart.clear()

  const level = trendData.value.level
  const unitName = level === 'order' ? '订单' : '上下文'

  // Check if data is grouped (multiple series)
  if (trendData.value.grouped && trendData.value.series) {
    console.log('Rendering GROUPED chart with', trendData.value.series.length, 'series')
    // Multi-series grouped data
    const allDates = new Set()
    const seriesData = []

    // Collect all unique dates from all series
    trendData.value.series.forEach(s => {
      s.data.forEach(d => allDates.add(d.date))
    })

    const sortedDates = Array.from(allDates).sort()

    // Create series configurations
    const colors = ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#909399', '#00D0B8', '#9B59B6', '#3498DB']

    trendData.value.series.forEach((s, index) => {
      // Create a map of date -> data for this series
      const dataMap = {}
      s.data.forEach(d => {
        dataMap[d.date] = d
      })

      // Map sorted dates to badcase_rate values (null for missing dates)
      const values = sortedDates.map(date => {
        return dataMap[date] ? dataMap[date].badcase_rate : null
      })

      seriesData.push({
        name: s.group_value,
        type: 'line',
        data: values,
        smooth: true,
        lineStyle: {
          width: 2
        },
        itemStyle: {
          color: colors[index % colors.length]
        },
        connectNulls: true
      })
    })

    chart.setOption({
      tooltip: {
        trigger: 'axis',
        formatter: (params) => {
          let result = `${params[0].axisValue}<br/>`
          params.forEach(param => {
            if (param.value !== null) {
              result += `${param.marker}${param.seriesName}: ${param.value}%<br/>`
            }
          })
          return result
        }
      },
      legend: {
        data: trendData.value.series.map(s => s.group_value),
        top: 10,
        type: 'scroll'
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        top: 50,
        containLabel: true
      },
      xAxis: {
        type: 'category',
        data: sortedDates,
        axisLabel: {
          rotate: trendGranularity.value === 'day' ? 45 : 0
        }
      },
      yAxis: {
        type: 'value',
        name: 'Badcase率 (%)',
        axisLabel: {
          formatter: '{value}%'
        }
      },
      series: seriesData
    })
  } else {
    // Single series (ungrouped data)
    const data = trendData.value.data

    chart.setOption({
      tooltip: {
        trigger: 'axis',
        formatter: (params) => {
          const point = params[0]
          const dataItem = data[point.dataIndex]
          return `${point.axisValue}<br/>
                  Badcase率: ${dataItem.badcase_rate}%<br/>
                  Badcase${unitName}: ${dataItem.badcase}个<br/>
                  总${unitName}: ${dataItem.total}个`
        }
      },
      grid: {
        left: '3%',
        right: '4%',
        bottom: '3%',
        containLabel: true
      },
      xAxis: {
        type: 'category',
        data: data.map(d => d.date),
        axisLabel: {
          rotate: trendGranularity.value === 'day' ? 45 : 0
        }
      },
      yAxis: {
        type: 'value',
        name: 'Badcase率 (%)',
        axisLabel: {
          formatter: '{value}%'
        }
      },
      series: [{
        name: `${level === 'order' ? '订单级' : '上下文级'}Badcase率`,
        type: 'line',
        data: data.map(d => d.badcase_rate),
        smooth: true,
        lineStyle: {
          width: 2
        },
        itemStyle: {
          color: '#409EFF'
        },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [{
              offset: 0, color: 'rgba(64, 158, 255, 0.3)'
            }, {
              offset: 1, color: 'rgba(64, 158, 255, 0.05)'
            }]
          }
        }
      }]
    })
  }
}

// Load and render field distribution chart
const loadFieldDistribution = async () => {
  try {
    let response

    // Check if using advanced filter mode
    if (isAdvancedMode.value && advancedFilterConfig.value) {
      // Use advanced filter API
      const params = {
        field: distributionField.value,
        level: distributionLevel.value
      }
      response = await recordAPI.getFieldDistributionAdvanced(params, advancedFilterConfig.value)
    } else {
      // Use simple filter API
      const params = {
        field: distributionField.value,
        level: distributionLevel.value,
        ...filters.value
      }

      // Handle date range filters
      if (params.order_date_range && params.order_date_range.length === 2) {
        params.order_date_start = params.order_date_range[0]
        params.order_date_end = params.order_date_range[1]
      }
      delete params.order_date_range

      if (params.anno_date_range && params.anno_date_range.length === 2) {
        params.anno_date_start = params.anno_date_range[0]
        params.anno_date_end = params.anno_date_range[1]
      }
      delete params.anno_date_range

      // Remove empty values
      Object.keys(params).forEach(key => {
        if (params[key] === '' || params[key] === null || (Array.isArray(params[key]) && params[key].length === 0)) {
          delete params[key]
        }
      })

      response = await recordAPI.getFieldDistribution(params)
    }

    distributionData.value = response
    await nextTick()
    renderDistributionChart()
  } catch (error) {
    ElMessage.error('加载字段分布数据失败')
    console.error('Failed to load field distribution:', error)
  }
}

// Handle chart click to filter data
const handleDistributionChartClick = async (params) => {
  // 获取点击的字段值
  const fieldValue = params.name
  const field = distributionField.value

  // 构建点击产生的新筛选条件
  const clickCondition = {
    field: field,
    operator: 'equals',
    value: fieldValue
  }

  // 如果当前有高级筛选，需要保留原有的筛选条件
  let finalConditions = []
  if (isAdvancedMode.value && advancedFilterConfig.value && advancedFilterConfig.value.conditions) {
    // 保留原有的筛选条件
    finalConditions = [...advancedFilterConfig.value.conditions, clickCondition]
  } else {
    // 没有原有筛选，只使用点击的条件
    finalConditions = [clickCondition]
  }

  loading.value = true
  // Reset to page 1 when applying new filter
  currentPage.value = 1

  try {
    const requestData = {
      conditions: finalConditions,
      logic: 'and',  // 使用AND逻辑：既要满足原有筛选，又要满足点击条件
      page: currentPage.value,
      page_size: pageSize.value,
      sort_by: sortBy.value,
      sort_order: sortOrder.value
    }

    const response = await recordAPI.advancedFilter(requestData)

    records.value = response.data
    total.value = response.total

    // 注意：不修改 isAdvancedMode 和 advancedFilterConfig
    // 这样点击饼状图只是临时查看数据，不影响筛选状态

    // Update statistics only
    fetchStatistics()

    // 滚动到表格位置
    nextTick(() => {
      const mainContent = document.querySelector('.main-content .el-main')
      if (mainContent) {
        mainContent.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }
    })

    ElMessage.success(`已筛选 ${field}: ${fieldValue}，找到 ${response.total} 条记录`)
  } catch (error) {
    console.error('Chart click filter failed:', error)
    ElMessage.error('筛选失败')
  } finally {
    loading.value = false
  }
}

// Render distribution chart (stacked bar chart)
const renderDistributionChart = () => {
  if (!distributionData.value || !distributionChart.value) return

  // 获取或初始化图表实例
  distributionChartInstance = echarts.getInstanceByDom(distributionChart.value)
  if (!distributionChartInstance) {
    distributionChartInstance = echarts.init(distributionChart.value)
  }
  const chart = distributionChartInstance
  const data = distributionData.value.data

  // 颜色方案
  const colors = ['#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de', '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc']

  // 转换数据格式为饼图需要的格式
  const pieData = data.map((item, index) => ({
    name: item.name,
    value: item.count,
    itemStyle: {
      color: colors[index % colors.length]
    }
  }))

  chart.setOption({
    tooltip: {
      trigger: 'item',
      formatter: (params) => {
        return `${params.name}<br/>
                数量: ${params.value}<br/>
                占比: ${params.percent}%`
      }
    },
    legend: {
      orient: 'vertical',
      right: '10%',
      top: 'center',
      textStyle: {
        fontSize: 12
      }
    },
    series: [{
      name: distributionField.value,
      type: 'pie',
      radius: ['40%', '70%'],  // 环形饼图
      center: ['40%', '50%'],
      data: pieData,
      emphasis: {
        itemStyle: {
          shadowBlur: 10,
          shadowOffsetX: 0,
          shadowColor: 'rgba(0, 0, 0, 0.5)'
        }
      },
      label: {
        formatter: '{b}: {d}%'
      },
      labelLine: {
        show: true
      }
    }]
  })

  // 添加点击事件监听
  chart.off('click') // 先移除旧的监听器，避免重复添加
  chart.on('click', handleDistributionChartClick)
}

// 处理折叠面板展开事件
const handleCollapseChange = (activeNames) => {
  // 处理趋势图
  if (activeNames.includes('trend')) {
    nextTick(() => {
      setTimeout(() => {
        trendChartInstance && trendChartInstance.resize()
      }, 300)
    })
  }
  // 处理分布图
  if (activeNames.includes('distribution')) {
    nextTick(() => {
      setTimeout(() => {
        distributionChartInstance && distributionChartInstance.resize()
      }, 300)
    })
  }
}

// ========== 选择功能 ==========

// 处理表格选择变化
const handleSelectionChange = (selection) => {
  if (isUpdatingSelection) return  // 跳过程序触发的选择变化

  // 获取当前页所有行的 ID
  const currentPageIds = new Set(records.value.map(r => r.id))

  // 记录之前当前页选中的 ID
  const previousPageSelectedIds = new Set(currentPageSelectedIds.value)

  // 更新当前页选中状态
  const newPageSelectedIds = new Set()
  selection.forEach(row => {
    newPageSelectedIds.add(row.id)
    selectedRecords.value.add(row.id)  // 添加到全局选中集合
  })
  currentPageSelectedIds.value = newPageSelectedIds

  // 找出被取消选中的行（之前在当前页选中，现在未选中）
  previousPageSelectedIds.forEach(id => {
    if (currentPageIds.has(id) && !newPageSelectedIds.has(id)) {
      // 该行在当前页，但被取消了，从全局选中集合中移除
      selectedRecords.value.delete(id)
    }
  })
}

// 判断行是否可选（始终可选）
const selectable = (row, index) => {
  return true
}

// 清空选择
const clearSelection = () => {
  selectedRecords.value.clear()
  currentPageSelectedIds.value.clear()
  // 清除表格的选中状态
  if (tableRef.value) {
    tableRef.value.clearSelection()
  }
  ElMessage.success('已清空选择')
}

// 随机选择N条数据
const handleRandomSelect = async () => {
  const count = randomSelectCount.value

  if (count <= 0 || count > total.value) {
    ElMessage.warning('请输入有效的数量')
    return
  }

  // 先清空当前选择
  selectedRecords.value.clear()

  // 获取所有符合筛选条件的数据
  let allRecords = []
  const totalPages = Math.ceil(total.value / pageSize.value)

  // 如果只有一页，直接使用当前数据
  if (totalPages === 1) {
    allRecords = [...records.value]
  } else {
    // 需要获取所有页的数据
    ElMessage.info('正在获取所有数据...')

    for (let page = 1; page <= totalPages; page++) {
      let pageData = []
      if (isAdvancedMode.value && advancedFilterConfig.value) {
        const response = await recordAPI.advancedFilter({
          conditions: advancedFilterConfig.value.conditions,
          logic: advancedFilterConfig.value.logic,
          page: page,
          page_size: pageSize.value
        })
        pageData = response.data || []
      } else {
        const response = await recordAPI.getRecords({
          page: page,
          page_size: pageSize.value,
          sort_by: sortBy.value,
          sort_order: sortOrder.value,
          ...filters.value
        })
        pageData = response.data || []
      }
      allRecords.push(...pageData)

      if (page % 10 === 0) {
        ElMessage.info(`已获取 ${pageData.length * page}/${total.value} 条数据...`)
      }
    }
    ElMessage.success(`共获取 ${allRecords.length} 条数据`)
  }

  // Fisher-Yates 随机打乱
  for (let i = allRecords.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[allRecords[i], allRecords[j]] = [allRecords[j], allRecords[i]]
  }

  // 选择前 N 个
  const selectedData = []
  for (let i = 0; i < count; i++) {
    selectedRecords.value.add(allRecords[i].id)
    selectedData.push(allRecords[i])
  }
  // 保存选中的完整记录数据
  selectedRecordsData.value = selectedData

  // 更新当前页的选中状态（用于恢复表格选中状态）
  currentPageSelectedIds.value.clear()
  records.value.forEach(row => {
    if (selectedRecords.value.has(row.id)) {
      currentPageSelectedIds.value.add(row.id)
    }
  })

  // 更新表格选中状态
  isUpdatingSelection = true
  nextTick(() => {
    records.value.forEach(row => {
      if (currentPageSelectedIds.value.has(row.id)) {
        tableRef.value.toggleRowSelection(row, true)
      }
    })
    setTimeout(() => {
      isUpdatingSelection = false
    }, 100)
  })

  randomSelectDialogVisible.value = false
  ElMessage.success(`已随机选择 ${selectedRecords.value.size} 条数据`)
}

// ========== LS数据导出功能 ==========

// 将导出数据格式化为Markdown文本
const formatExportToMarkdown = (item) => {
  let markdown = ''

  // ## context
  if (item.上下文 && item.上下文.length > 0) {
    markdown += '## context\n'
    item.上下文.forEach(msg => {
      const speaker = msg.author === 'User' ? 'User' : 'Advisor'
      markdown += `${speaker}: ${msg.text}\n`
    })
    markdown += '\n'
  }

  // ## label and strategy - 当 predict_check 存在或有 strategy 字段时显示
  const predictCheck = item.predict_check
  if ((predictCheck && predictCheck.trim() !== '') || (item.strategy_label && item.strategy_content)) {
    markdown += '## label and strategy\n'

    // 如果有 strategy_label 和 strategy_content，显示当前策略
    if (item.strategy_label && item.strategy_content) {
      markdown += `当前策略: ${item.strategy_label} | ${item.strategy_content}\n\n`
    }

    // 显示说明文字
    markdown += '下面为 label | strategy 候选集, 即当前context 对应的回复策略标签，以及具体的策略回复方向。\n'
    markdown += '在后续的回复中，采用的是第一个候选集进行输出，非第一个候选集为没有采用的其他候选集。\n'

    // 从 all_predicts 中提取每个 text 对应的所有 strategy
    if (item.all_predicts && Array.isArray(item.all_predicts)) {
      // 遍历每个 text 对应的策略列表
      item.all_predicts.forEach((strategyList, idx) => {
        if (Array.isArray(strategyList) && strategyList.length > 0) {
          // 获取该 text 对应的标注结果
          const annotateResult = item[`predict_${idx}_result`]
          // 只有有非空标注结果的才展示
          if (annotateResult && annotateResult.trim() !== '') {
            strategyList.forEach((strategyItem, sIdx) => {
              const label = strategyItem.Secondary_label || ''
              const strategy = strategyItem.Strategy || ''
              if (label && strategy) {
                markdown += `${sIdx + 1}. ${label}(label) | ${strategy}(strategy)\n`
                markdown += `        - 标注结果: ${annotateResult}\n`
              }
            })
          }
        }
      })
    }
    markdown += '\n'
  }

  // ## reply candidate
  if (item.text_list && item.text_list.length > 0) {
    markdown += '## reply candidate\n'
    item.text_list.forEach((textItem, index) => {
      markdown += `${index + 1}. ${textItem.text}\n`
      markdown += `        - 标注结果: ${textItem.label || ''}\n`

      // 如果 label 为 n，添加"内容与上文重复"的标签
      if (textItem.label === 'n') {
        markdown += '        - 标签: 内容与上文重复\n'
      }
    })
    markdown += '\n'
  }

  // ## 其他标注结果
  markdown += '## 其他标注结果\n'
  markdown += `问题定位: ${item.问题定位 || ''}\n`
  markdown += `问题类型: ${Array.isArray(item.问题类型) ? item.问题类型.join(', ') : (item.问题类型 || '')}\n`
  markdown += `标注备注: ${item.badcase_extra_remark || ''}\n`

  return markdown
}

// 从LS链接中解析task_id
const parseTaskIdFromLSLink = (lsLink) => {
  if (!lsLink) return null
  // 处理对象形式的链接 {link: "http://..."}
  if (typeof lsLink === 'object' && lsLink.link) {
    lsLink = lsLink.link
  }
  // 处理字符串形式的链接
  if (typeof lsLink === 'string' && lsLink.includes('task=')) {
    // 使用 pop() 获取最后一个元素（替代 Python 的 [-1]）
    const parts = lsLink.split('task=')
    const afterTask = parts[parts.length - 1]  // 获取 task= 后面的部分
    return afterTask.split('&')[0]  // 获取 & 之前的 task_id
  }
  return null
}

// 从Label Studio获取task数据
const getTaskFromLS = async (taskId) => {
  try {
    const response = await fetch(`http://192.168.12.228:8080/api/tasks/${taskId}`, {
      headers: {
        'Authorization': 'Token a7609b112daeebc7d7c1cb30c92e118d4853e9e8'
      },
      timeout: 15000
    })
    if (response.ok) {
      return await response.json()
    }
  } catch (error) {
    console.error(`获取task ${taskId} 失败:`, error)
  }
  return null
}

// 从annotations中提取字段值
const extractAnnotationValue = (annotations, fromName) => {
  if (!annotations || !annotations.length) return null
  const annotation = annotations[0]
  if (!annotation.result) return null
  const result = annotation.result.find(r => r.from_name === fromName)
  if (result && result.value) {
    if (result.value.choices) {
      return result.value.choices[0]
    }
    if (result.value.text) {
      return result.value.text[0]
    }
  }
  return null
}

// 导出LS数据
const handleExportLSData = async () => {
  if (selectedRecords.value.size === 0) {
    ElMessage.warning('请先选择要导出的数据')
    return
  }

  exportLoading.value = true
  const exportedData = []
  const failedTasks = []

  // 使用随机选择时保存的完整数据
  const allRecords = [...selectedRecordsData.value]

  ElMessage.info(`开始处理 ${allRecords.length} 条选中的数据，调用LS API获取详细信息...`)

  try {
    // 遍历所有记录，调用LS API获取详细信息
    for (let i = 0; i < allRecords.length; i++) {
      const record = allRecords[i]
      const lsLinkObj = record['LS链接'] || record.LS链接
      const lsLink = lsLinkObj?.link || lsLinkObj || ''

      // 构建导出记录的基本信息
      const exportItem = {
        ls_link: lsLink,
        问题定位: record.问题定位,
        问题类型: record.问题类型,
        badcase_extra_remark: record.标注备注 || record.备注 || ''
      }

      // 从LS获取详细信息
      if (lsLink) {
        const taskId = parseTaskIdFromLSLink(lsLink)
        if (taskId) {
          const taskData = await getTaskFromLS(taskId)

          if (taskData && taskData.data) {
            // 提取上下文（对话历史）
            const mscList = taskData.data.msc_list || []
            if (mscList.length > 0) {
              // 转换为简化格式
              exportItem.上下文 = mscList.map(msg => ({
                author: msg.author,
                text: msg.text,
                timestamp: msg.timestamp
              }))
            }

            // 提取 all_predicts (所有策略列表)
            if (taskData.data.all_predicts) {
              try {
                // all_predicts 可能是字符串格式的JSON，需要解析
                const allPredictsValue = taskData.data.all_predicts
                if (typeof allPredictsValue === 'string') {
                  exportItem.all_predicts = JSON.parse(allPredictsValue)
                } else {
                  exportItem.all_predicts = allPredictsValue
                }
              } catch (e) {
                console.warn('解析 all_predicts 失败:', e)
              }
            }

            // 提取 strategy 字段
            if (taskData.data.strategy) {
              const strategyValue = taskData.data.strategy
              // 解析 "A2.2 | Identify third party..." 格式
              if (strategyValue.includes('|')) {
                const parts = strategyValue.split('|')
                exportItem.strategy_label = parts[0].trim()
                exportItem.strategy_content = parts[1].trim()
              } else {
                exportItem.strategy_label = ''
                exportItem.strategy_content = strategyValue
              }
            }

            // 提取 predict_0 到 predict_9
            for (let j = 0; j <= 9; j++) {
              const predictKey = `predict_${j}`
              if (taskData.data[predictKey]) {
                exportItem[predictKey] = taskData.data[predictKey]
              }
            }

            // 从 annotations 中提取 predict_0 到 predict_9 的标注结果
            for (let j = 0; j <= 9; j++) {
              const predictResultKey = `predict_${j}_result`
              const result = extractAnnotationValue(taskData.annotations, `predict_${j}`)
              if (result) {
                exportItem[predictResultKey] = result
              }
            }

            // 提取 predict_check (判断是 strategy 还是 label)
            const predictCheck = extractAnnotationValue(taskData.annotations, 'predict_check')
            if (predictCheck) {
              exportItem.predict_check = predictCheck
            }

            // 提取text_0 到 text_4，整合成列表（每个item包含text和label）
            const textList = []
            for (let j = 0; j <= 5; j++) {
              const textKey = `text_${j}`
              const textValue = taskData.data[textKey]
              if (textValue) {
                const label = extractAnnotationValue(taskData.annotations, `text_${j}`)
                textList.push({
                  index: j,
                  text: textValue,
                  label: label || ''
                })
              }
            }
            if (textList.length > 0) {
              exportItem.text_list = textList
            }

            // 提取badcase_detail_predict/reply (额外备注)
            let badcaseDetail = extractAnnotationValue(taskData.annotations, 'badcase_detail_predict')
            if (!badcaseDetail) {
              badcaseDetail = extractAnnotationValue(taskData.annotations, 'badcase_detail_reply')
            }
            if (badcaseDetail) {
              exportItem.badcase_extra_remark = badcaseDetail
            }
          } else {
            failedTasks.push({ id: record.id, taskId, lsLink })
          }
        }
      }

      exportedData.push(exportItem)

      // 每处理50条显示进度
      if ((i + 1) % 50 === 0 || i === allRecords.length - 1) {
        ElMessage.success(`已处理 ${i + 1}/${allRecords.length} 条数据`)
      }
    }

    // 生成并下载文件
    const timestamp = new Date().toISOString().slice(0, 10)
    // 获取 URL 中的 filter 参数
    const urlParams = new URLSearchParams(window.location.search)
    const filterId = urlParams.get('filter')
    const filename = filterId ? `ls_export_${timestamp}_${filterId}.txt` : `ls_export_${timestamp}.txt`

    // 生成Markdown格式内容
    const textContent = exportedData.map(item => {
      return formatExportToMarkdown(item)
    }).join('\n' + '='.repeat(80) + '\n')

    // 创建下载
    const blob = new Blob([textContent], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)

    // 显示导出结果
    ElMessage.success(`导出完成！共 ${exportedData.length} 条数据`)
    if (failedTasks.length > 0) {
      ElMessage.warning(`${failedTasks.length} 条数据获取LS信息失败，已跳过`)
      console.warn('失败的task:', failedTasks)
    }

  } catch (error) {
    console.error('导出失败:', error)
    ElMessage.error('导出失败: ' + (error.message || '未知错误'))
  } finally {
    exportLoading.value = false
  }
}

// 导出订单ID
const handleExportOrderIds = () => {
  if (selectedRecords.value.size === 0) {
    ElMessage.warning('请先选择要导出的数据')
    return
  }

  // 提取所有选中的订单ID和问题类型
  let orderData = []

  // 优先使用 selectedRecordsData（随机选择时填充）
  if (selectedRecordsData.value.length > 0) {
    orderData = selectedRecordsData.value.map(record => {
      const orderId = record.order_id
      const problemType = Array.isArray(record.问题类型)
        ? record.问题类型.join(', ')
        : (record.问题类型 || '')
      return { [orderId]: problemType }
    }).filter(item => Object.keys(item)[0]) // 过滤掉没有订单ID的
  } else {
    // 如果 selectedRecordsData 为空，从当前所有记录中提取选中的订单ID
    // 注意：这种情况下只能获取当前页的数据，跨页选择的数据无法获取
    const selectedIds = new Set(selectedRecords.value)
    orderData = records.value
      .filter(record => selectedIds.has(record.id))
      .map(record => {
        const orderId = record.order_id
        const problemType = Array.isArray(record.问题类型)
          ? record.问题类型.join(', ')
          : (record.问题类型 || '')
        return { [orderId]: problemType }
      })
      .filter(item => Object.keys(item)[0]) // 过滤掉没有订单ID的

    if (orderData.length < selectedRecords.value.size) {
      ElMessage.warning(`注意：只能导出当前页的 ${orderData.length} 个订单ID，跨页选择的数据无法导出。建议使用"随机选择"功能后再导出。`)
    }
  }

  if (orderData.length === 0) {
    ElMessage.warning('没有可导出的订单ID')
    return
  }

  // 生成文件内容
  const content = JSON.stringify(orderData, null, 2)

  // 获取文件名
  const timestamp = new Date().toISOString().slice(0, 10)
  const urlParams = new URLSearchParams(window.location.search)
  const filterId = urlParams.get('filter')
  const filename = filterId ? `order_ids_${timestamp}_${filterId}.txt` : `order_ids_${timestamp}.txt`

  // 创建下载
  const blob = new Blob([content], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)

  ElMessage.success(`导出完成！共 ${orderData.length} 个订单ID`)
}

// Mounted
onMounted(async () => {
  // 自动同步源文件（检查MD5是否变化）
  try {
    const result = await recordAPI.syncUploads()

    // 显示同步信息
    if (result.auto_import && result.auto_import.length > 0) {
      const autoImportInfo = result.auto_import[0]
      if (autoImportInfo.action === 'reloaded') {
        ElMessage.success(`检测到数据更新，已重新加载`)
      } else if (autoImportInfo.action === 'unchanged') {
        console.log('数据未变化')
      }
    }

    // 获取源文件信息
    try {
      const info = await recordAPI.getSourceFileInfo()
      sourceFileInfo.value = {
        modified: info.modified ? formatDateTime(info.modified) : null,
        size_formatted: info.size_formatted || null,
        record_count: info.record_count || 0
      }
    } catch (err) {
      console.error('获取源文件信息失败:', err)
    }
  } catch (error) {
    console.error('同步源文件失败:', error)
  }

  // 检查URL中是否有筛选配置ID，如果有则加载
  const presetLoaded = await loadFilterPresetFromURL()

  // 如果没有从URL加载配置，则加载默认数据
  if (!presetLoaded) {
    fetchRecords()
    fetchStatistics()
  }
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  max-height: 100vh;
  background: #f5f5f5;
  overflow: hidden;
}

/* 顶部工具栏 */
.top-toolbar {
  background: white;
  border-bottom: 1px solid #e4e7ed;
  padding: 0 24px;
  z-index: 100;
  flex-shrink: 0;
}

.toolbar-content {
  display: flex;
  justify-content: space-between;
  align-items: center;
  height: 64px;
  max-width: 1920px;
  margin: 0 auto;
  width: 100%;
}

.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 500;
  color: #303133;
}

.toolbar-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.upload-progress-bar {
  background: #ecf5ff;
  border-top: 1px solid #d9ecff;
  padding: 12px 24px;
}

.progress-container {
  max-width: 600px;
  margin: 0 auto;
}

.progress-info {
  display: flex;
  justify-content: space-between;
  margin-top: 8px;
  font-size: 12px;
  color: #606266;
}

/* 主容器：横向布局侧边栏和内容区 */
.main-container {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.sidebar {
  background: white;
  border-right: 1px solid #e0e0e0;
  width: 600px;
  flex-shrink: 0;
  height: 100%;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.sidebar-content {
  padding: 20px;
  overflow-y: auto;
  flex: 1;
}

/* 折叠面板样式 */
.sidebar-collapse {
  border: none;
}

.sidebar-collapse :deep(.el-collapse-item__header) {
  font-weight: 500;
  font-size: 15px;
  background-color: #f5f7fa;
  padding: 12px 16px;
  border-radius: 4px;
  margin-bottom: 8px;
}

.sidebar-collapse :deep(.el-collapse-item__wrap) {
  border: none;
  background: transparent;
}

.sidebar-collapse :deep(.el-collapse-item__content) {
  padding: 16px 0;
}

/* 图表折叠面板样式 */
.charts-section {
  border: none;
}

.charts-section :deep(.el-collapse-item__header) {
  font-weight: 600;
  font-size: 16px;
  color: #303133;
  padding: 14px 16px;
  background-color: #f5f7fa;
  border-radius: 6px;
  margin-bottom: 12px;
  transition: all 0.3s ease;
}

.charts-section :deep(.el-collapse-item__header:hover) {
  background-color: #e4e7ed;
}

.charts-section :deep(.el-collapse-item__wrap) {
  border: none;
  background: transparent;
}

.charts-section :deep(.el-collapse-item__content) {
  padding: 0;
}

.charts-section :deep(.el-collapse-item__arrow) {
  color: #606266;
  font-weight: bold;
  margin-right: 12px;
}

/* 模式切换 */
.mode-switch {
  margin-bottom: 16px;
}

/* 配置区域 */
.config-section {
  margin-bottom: 20px;
}

.section-title {
  font-size: 14px;
  font-weight: 500;
  color: #303133;
  margin: 0 0 12px 0;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.filter-card {
  margin-bottom: 20px;
}

.filter-card :deep(.el-card__header) {
  padding: 12px 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header-title {
  font-weight: 600;
  font-size: 14px;
}

.main-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* 移除Element Plus默认内边距 */
.main-content :deep(.el-header) {
  padding: 0;
}

.main-content :deep(.el-main) {
  padding: 20px;
}

.header-content {
  padding: 16px 24px;
  background: white;
  border-bottom: 1px solid #e4e7ed;
}

.header-content h2 {
  margin: 0 0 15px 0;
  font-size: 20px;
  color: #333;
}

.statistics-bar {
  display: flex;
  align-items: center;
  gap: 30px;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.stat-label {
  font-size: 16px;
  color: #666;
}

.stat-value {
  font-size: 22px;
  font-weight: bold;
  color: #409eff;
}

.stat-value.error {
  color: #f56c6c;
}

.charts-section {
  margin-bottom: 20px;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
}

.chart-controls {
  display: flex;
  align-items: center;
  gap: 10px;
}

.table-card {
  flex: 1;
}

.grouped-table {
  width: 100%;
}

/* 分组卡片样式 */
.group-card {
  margin-bottom: 20px;
  border: 2px solid #e4e7ed;
  border-radius: 8px;
  transition: all 0.3s ease;
}

.group-card:hover {
  border-color: #409eff;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.15);
}

.group-card:last-child {
  margin-bottom: 0;
}

/* 分组卡片标题 */
.group-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
}

.group-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.group-title-text {
  font-weight: 600;
  font-size: 16px;
  color: #303133;
}

/* 保留旧的 group-header 样式以防其他地方使用 */
.group-header {
  display: flex;
  align-items: center;
  gap: 15px;
  width: 100%;
}

.group-title {
  font-weight: 600;
  font-size: 14px;
}

/* 多级分组表格样式 - 确保条纹和边框显示 */
.multi-level-group-table.el-table--border :deep(.el-table__inner-wrapper::after) {
  width: 100%;
}

.multi-level-group-table.el-table--striped :deep(.el-table__body tr.el-table__row--striped td.el-table__cell) {
  background-color: #fafafa;
}

.multi-level-group-table :deep(.el-table__cell) {
  border-right: 1px solid #ebeef5;
}

/* 表格单元格内容居中对齐 */
:deep(.el-table .el-table__cell) {
  text-align: center !important;
}

:deep(.el-table th.el-table__cell) {
  text-align: center !important;
}

:deep(.el-table td.el-table__cell .cell) {
  text-align: center !important;
}

.multi-level-group-table :deep(.el-table th.el-table__cell) {
  background-color: #f5f7fa;
  border-right: 1px solid #ebeef5;
}

.pagination-container {
  display: flex;
  justify-content: flex-end;
  margin-top: 20px;
}

/* 导出按钮区域 */
.export-section {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid #ebeef5;
  gap: 12px;
}

.selection-tip {
  color: #909399;
  font-size: 14px;
  margin-left: 8px;
}

/* 源文件信息样式 */
.source-file-info {
  margin-top: 20px;
  padding: 16px;
  background: #f8f9fa;
  border-radius: 8px;
  border: 1px solid #e9ecef;
}

.source-file-content {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}

.source-file-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.source-file-details {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
}

.file-info-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #606266;
}
</style>
