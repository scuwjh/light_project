<template>
  <div class="dashboard">
    <!-- 左侧侧边栏 -->
    <el-aside width="280px" class="sidebar">
      <div class="sidebar-content">
        <!-- 上传按钮 -->
        <div class="upload-section">
          <el-upload
            :action="uploadUrl"
            :on-success="handleUploadSuccess"
            :on-error="handleUploadError"
            :before-upload="beforeUpload"
            :show-file-list="false"
            accept=".jsonl"
          >
            <el-button type="primary" style="width: 100%">上传JSONL文件</el-button>
          </el-upload>
        </div>

        <!-- 分组设置 -->
        <el-card class="filter-card" shadow="hover">
          <template #header>
            <div class="card-header-title">分组设置</div>
          </template>
          <el-form label-position="top" size="small">
            <el-form-item label="分组字段">
              <el-select v-model="groupBy" placeholder="请选择分组字段" clearable @change="handleGroupChange">
                <el-option label="不分组" value=""></el-option>
                <el-option label="订单ID" value="order_id"></el-option>
                <el-option label="问题定位" value="问题定位"></el-option>
                <el-option label="模型ID" value="model_id"></el-option>
                <el-option label="阶段" value="stage"></el-option>
                <el-option label="产品" value="product"></el-option>
                <el-option label="标注人" value="anno_by"></el-option>
                <el-option label="订单日期" value="order_date"></el-option>
                <el-option label="AB测试基线" value="ab_test_baseline"></el-option>
              </el-select>
            </el-form-item>
          </el-form>
        </el-card>

        <!-- 筛选条件 -->
        <el-card class="filter-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="card-header-title">筛选条件</div>
              <el-button text @click="resetFilters" size="small">清空筛选</el-button>
            </div>
          </template>
          <el-form label-position="top" size="small">
            <el-form-item label="Badcase">
              <el-select v-model="filters.is_badcase" placeholder="全部" clearable>
                <el-option label="是" :value="true"></el-option>
                <el-option label="否" :value="false"></el-option>
              </el-select>
            </el-form-item>

            <el-form-item label="问题定位">
              <el-input v-model="filters.问题定位" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="模型ID">
              <el-input v-model="filters.model_id" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="阶段">
              <el-input v-model="filters.stage" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="产品">
              <el-input v-model="filters.product" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="标注人">
              <el-input v-model="filters.anno_by" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="订单日期">
              <el-input v-model="filters.order_date" placeholder="请输入" clearable></el-input>
            </el-form-item>

            <el-form-item label="搜索">
              <el-input
                v-model="filters.search"
                placeholder="订单ID/模型ID/备注"
                clearable
              >
                <template #append>
                  <el-button icon="Search"></el-button>
                </template>
              </el-input>
            </el-form-item>

            <el-button type="primary" @click="applyFilters" style="width: 100%">应用筛选</el-button>
          </el-form>
        </el-card>
      </div>
    </el-aside>

    <!-- 主内容区 -->
    <el-container class="main-content">
      <el-header height="auto">
        <div class="header-content">
          <h2>JSONL数据分析系统</h2>

          <!-- 统计信息 -->
          <div v-if="statistics" class="statistics-bar">
            <div class="stat-item">
              <span class="stat-label">总记录数:</span>
              <span class="stat-value">{{ statistics.total_records }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">Badcase:</span>
              <span class="stat-value error">{{ statistics.badcase_count }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">Badcase率:</span>
              <span class="stat-value">{{ (statistics.badcase_rate * 100).toFixed(2) }}%</span>
            </div>
            <el-button text @click="showCharts = !showCharts" size="small">
              {{ showCharts ? '隐藏图表' : '显示图表' }}
            </el-button>
          </div>
        </div>
      </el-header>

      <el-main>
        <!-- 图表区域 -->
        <div v-if="showCharts && statistics" class="charts-section">
          <el-row :gutter="20">
            <el-col :span="12">
              <el-card shadow="hover">
                <template #header>问题定位分布</template>
                <div ref="问题定位Chart" style="height: 250px"></div>
              </el-card>
            </el-col>
            <el-col :span="12">
              <el-card shadow="hover">
                <template #header>问题类型分布</template>
                <div ref="问题类型Chart" style="height: 250px"></div>
              </el-card>
            </el-col>
          </el-row>
        </div>

        <!-- 表格区域 -->
        <el-card class="table-card" shadow="hover">
          <!-- 非分组模式 -->
          <el-table
            v-if="!groupBy"
            :data="records"
            v-loading="loading"
            stripe
            border
            @sort-change="handleSortChange"
            style="width: 100%"
            max-height="600"
          >
            <el-table-column prop="id" label="ID" width="80" sortable="custom"></el-table-column>
            <el-table-column prop="order_id" label="订单ID" width="200" show-overflow-tooltip></el-table-column>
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
            <el-table-column prop="order_date" label="订单日期" width="120"></el-table-column>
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
              <el-collapse v-model="expandedGroups" accordion>
                <el-collapse-item
                  v-for="group in groupedData"
                  :key="group.group_value"
                  :name="group.group_value"
                >
                  <template #title>
                    <div class="group-header">
                      <span class="group-title">{{ group.group_value }}</span>
                      <el-tag size="small">{{ group.count }} 条记录</el-tag>
                    </div>
                  </template>

                  <el-table :data="group.records" stripe border style="width: 100%">
                    <el-table-column prop="id" label="ID" width="80"></el-table-column>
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
                    <el-table-column prop="order_date" label="订单日期" width="120"></el-table-column>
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
                </el-collapse-item>
              </el-collapse>
            </div>
          </div>

          <!-- 分页 - 仅在非分组模式显示 -->
          <div v-if="!groupBy" class="pagination-container">
            <el-pagination
              v-model:current-page="currentPage"
              v-model:page-size="pageSize"
              :page-sizes="[20, 50, 100, 200]"
              :total="total"
              layout="total, sizes, prev, pager, next, jumper"
              @size-change="handleSizeChange"
              @current-change="handlePageChange"
            />
          </div>
        </el-card>
      </el-main>
    </el-container>
  </div>
</template>

<script setup>
// 导入略，继续下一部分
</script>

<style scoped>
/* 样式略，继续下一部分 */
</style>
