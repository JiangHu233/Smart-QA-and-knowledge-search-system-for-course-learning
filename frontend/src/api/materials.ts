import http from './http'
import type { FileExt, Material, MaterialStatus, PageQuery, PageResponse } from '@/types/api'

export interface MaterialListParams extends PageQuery {
  q?: string
  type?: FileExt
  status?: MaterialStatus
}

export function listMaterials(
  courseId: number,
  params: MaterialListParams = {},
): Promise<PageResponse<Material>> {
  return http
    .get<PageResponse<Material>>(`/courses/${courseId}/materials`, { params })
    .then((res) => res.data)
}

export function uploadMaterial(
  courseId: number,
  payload: { title: string; description?: string; file: File },
  onProgress?: (percent: number) => void,
): Promise<Material> {
  const form = new FormData()
  form.append('title', payload.title)
  if (payload.description) form.append('description', payload.description)
  form.append('upload', payload.file)
  return http
    .post<Material>(`/courses/${courseId}/materials`, form, {
      timeout: 0, // 不设应用层上传大小上限，上传超时交由部署/网络层控制
      onUploadProgress: (event) => {
        if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100))
      },
    })
    .then((res) => res.data)
}

export function getMaterial(materialId: number): Promise<Material> {
  return http.get<Material>(`/materials/${materialId}`).then((res) => res.data)
}

export async function downloadMaterial(materialId: number): Promise<Blob> {
  const res = await http.get<Blob>(`/materials/${materialId}/download`, {
    responseType: 'blob',
  })
  return res.data
}

export function offlineMaterial(materialId: number): Promise<Material> {
  return http.post<Material>(`/materials/${materialId}/offline`).then((res) => res.data)
}

export function restoreMaterial(materialId: number): Promise<Material> {
  return http.post<Material>(`/materials/${materialId}/restore`).then((res) => res.data)
}

export function retryMaterial(materialId: number): Promise<Material> {
  return http.post<Material>(`/materials/${materialId}/retry`).then((res) => res.data)
}
