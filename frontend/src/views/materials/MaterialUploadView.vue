<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import type { UploadFile, UploadUserFile } from 'element-plus'
import { uploadMaterial } from '@/api/materials'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.id)

const title = ref('')
const description = ref('')
const fileList = ref<UploadUserFile[]>([])
const progress = ref(0)
const submitting = ref(false)
const allowedExtensions = ['pdf', 'docx', 'txt', 'md']

const selectedFile = computed(() => fileList.value[0]?.raw as File | undefined)

function onFileChange(file: UploadFile): void {
  fileList.value = file ? [file] : []
  progress.value = 0
}

function onFileRemove(): void {
  fileList.value = []
  progress.value = 0
}

function checkExtension(file: File | undefined): string {
  if (!file) return '请选择要上传的文件'
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!allowedExtensions.includes(ext)) {
    return '仅支持 PDF / DOCX / TXT / MD 文件（以后端校验为准）'
  }
  return ''
}

async function handleSubmit(): Promise<void> {
  const extError = checkExtension(selectedFile.value)
  if (extError) {
    ElMessage.warning(extError)
    return
  }
  if (!title.value.trim()) {
    ElMessage.warning('请输入资料标题')
    return
  }
  if (title.value.trim().length > 255) {
    ElMessage.warning('资料标题不能超过 255 个字符')
    return
  }

  submitting.value = true
  progress.value = 0
  try {
    await uploadMaterial(
      courseId,
      {
        title: title.value.trim(),
        description: description.value.trim() || undefined,
        file: selectedFile.value as File,
      },
      (percent: number) => {
        progress.value = percent
      },
    )
    ElMessage.success('上传成功，资料正在解析处理中，可稍后刷新列表查看状态')
    void router.push(`/courses/${courseId}/materials`)
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '上传失败')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <h1 class="page-title">上传资料</h1>

    <el-card class="upload-card">
      <el-form label-width="90px" @submit.prevent>
        <el-form-item label="标题" required>
          <el-input
            v-model="title"
            maxlength="255"
            show-word-limit
            placeholder="同一课程内标题唯一（忽略大小写与首尾空格）"
          />
        </el-form-item>
        <el-form-item label="说明">
          <el-input
            v-model="description"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
            placeholder="资料说明（可选）"
          />
        </el-form-item>
        <el-form-item label="文件" required>
          <el-upload
            :file-list="fileList"
            :auto-upload="false"
            :limit="1"
            accept=".pdf,.docx,.txt,.md"
            drag
            class="upload-drag"
            @change="onFileChange"
            @remove="onFileRemove"
          >
            <div class="upload-tip">
              <el-icon size="32"><UploadFilled /></el-icon>
              <div>拖拽文件到此处，或点击选择</div>
              <div class="muted">仅支持 PDF / DOCX / TXT / MD；不限制大小，采用流式上传</div>
            </div>
          </el-upload>
        </el-form-item>
        <el-form-item v-if="submitting || progress > 0" label="进度">
          <el-progress :percentage="progress" class="upload-progress" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="handleSubmit">开始上传</el-button>
          <el-button @click="router.back()">取消</el-button>
        </el-form-item>
      </el-form>
      <p class="muted hint">
        上传后资料进入“处理中”状态，解析与索引由后台完成；完成后即可在课程内检索。
      </p>
    </el-card>
  </div>
</template>

<style scoped>
.upload-card {
  max-width: 760px;
}

.upload-drag {
  width: 100%;
}

.upload-tip {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 20px 0;
}

.upload-progress {
  width: 100%;
}

.muted {
  color: #94a3b8;
  font-size: 12px;
}

.hint {
  margin: 8px 0 0;
}
</style>
