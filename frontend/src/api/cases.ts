import { apiClient } from "./client";
import type {
  CaseDetail,
  ComplaintCase,
  CreateCasePayload,
  EvidenceUploadResponse,
  UpdateCasePayload,
} from "../types/resolveai";

export async function listCasesApi(): Promise<ComplaintCase[]> {
  const { data } = await apiClient.get<ComplaintCase[]>("/cases");
  return data;
}

export async function getCaseDetailApi(id: string): Promise<CaseDetail> {
  const { data } = await apiClient.get<CaseDetail>(`/cases/${id}`);
  return data;
}

export async function analyzeAndCreateCaseApi(payload: CreateCasePayload): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>("/cases/analyze", payload);
  return data;
}

export async function updateCaseApi(id: string, payload: UpdateCasePayload): Promise<CaseDetail> {
  const { data } = await apiClient.patch<CaseDetail>(`/cases/${id}`, payload);
  return data;
}

export async function uploadEvidenceApi(
  id: string,
  file: File,
  regenerateDraft = false
): Promise<EvidenceUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const { data } = await apiClient.post<EvidenceUploadResponse>(
    `/cases/${id}/evidence`,
    formData,
    {
      params: { regenerateDraft },
      headers: { "Content-Type": "multipart/form-data" },
    }
  );
  return data;
}

export async function deleteCaseApi(id: string): Promise<void> {
  await apiClient.delete(`/cases/${id}`);
}
