import axios from "axios";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = axios.create({
  baseURL: `${API_BASE}/api/v1`,
  withCredentials: true, // sends HttpOnly refresh-token cookie
});

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("access_token");
    if (token) config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let isRefreshing = false;
let queue: Array<(token: string) => void> = [];

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const original = err.config;
    if (err.response?.status !== 401 || original._retry) {
      return Promise.reject(err);
    }
    original._retry = true;

    if (isRefreshing) {
      return new Promise((resolve) => {
        queue.push((token) => {
          original.headers.Authorization = `Bearer ${token}`;
          resolve(api(original));
        });
      });
    }

    isRefreshing = true;
    try {
      const { data } = await axios.post(
        `${API_BASE}/api/v1/auth/refresh`,
        {},
        { withCredentials: true }
      );
      const newToken: string = data.access_token;
      localStorage.setItem("access_token", newToken);
      queue.forEach((cb) => cb(newToken));
      queue = [];
      original.headers.Authorization = `Bearer ${newToken}`;
      return api(original);
    } catch {
      localStorage.removeItem("access_token");
      window.location.href = "/login";
      return Promise.reject(err);
    } finally {
      isRefreshing = false;
    }
  }
);

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  register: (body: {
    email: string;
    password: string;
    first_name?: string;
    last_name?: string;
  }) => api.post("/auth/register", body),
  login: (body: { email: string; password: string }) =>
    api.post("/auth/login", body),
  me: () => api.get("/auth/me"),
  logout: () => api.post("/auth/logout"),
  updateProfile: (body: { first_name?: string; last_name?: string; email?: string }) =>
    api.put("/auth/me", body),
  changePassword: (body: { current_password: string; new_password: string }) =>
    api.post("/auth/change-password", body),
};

// ── Workspaces ────────────────────────────────────────────────────────────────
export type WorkspaceRole = "owner" | "admin" | "member";

export const workspaceApi = {
  list: () => api.get("/workspaces"),
  create: (body: { name: string; slug: string }) =>
    api.post("/workspaces", body),
  get: (id: string) => api.get(`/workspaces/${id}`),
  update: (id: string, body: { name?: string; slug?: string }) =>
    api.put(`/workspaces/${id}`, body),
  remove: (id: string) => api.delete(`/workspaces/${id}`),
  // Members
  listMembers: (id: string) => api.get(`/workspaces/${id}/members`),
  addMember: (id: string, body: { email: string; role: WorkspaceRole }) =>
    api.post(`/workspaces/${id}/members`, body),
  updateMemberRole: (id: string, userId: string, role: WorkspaceRole) =>
    api.put(`/workspaces/${id}/members/${userId}`, { role }),
  removeMember: (id: string, userId: string) =>
    api.delete(`/workspaces/${id}/members/${userId}`),
};

// ── Meetings ──────────────────────────────────────────────────────────────────
const wsHeader = (workspaceId: string) => ({ headers: { "X-Workspace-ID": workspaceId } });

// ── Billing ───────────────────────────────────────────────────────────────────
export const billingApi = {
  plans: () => api.get("/billing/plans"),
  subscription: (workspaceId: string) =>
    api.get("/billing/subscription", wsHeader(workspaceId)),
  checkout: (workspaceId: string, plan: string) =>
    api.post("/billing/checkout", { plan }, wsHeader(workspaceId)),
  portal: (workspaceId: string) =>
    api.post("/billing/portal", {}, wsHeader(workspaceId)),
};

export const meetingApi = {
  list: (workspaceId: string) =>
    api.get("/meetings", wsHeader(workspaceId)),
  get: (workspaceId: string, id: string) =>
    api.get(`/meetings/${id}`, wsHeader(workspaceId)),
  jobStatus: (workspaceId: string, id: string) =>
    api.get(`/meetings/${id}/job-status`, wsHeader(workspaceId)),
  assignments: (workspaceId: string, id: string) =>
    api.get(`/meetings/${id}/assignments`, wsHeader(workspaceId)),
  sendAssignments: (workspaceId: string, id: string) =>
    api.post(`/meetings/${id}/assignments/send`, {}, wsHeader(workspaceId)),
  remove: (workspaceId: string, id: string) =>
    api.delete(`/meetings/${id}`, wsHeader(workspaceId)),
  upload: (
    workspaceId: string,
    file: File,
    title: string,
    onUploadProgress?: (percent: number) => void
  ) => {
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    return api.post("/meetings/upload", form, {
      headers: {
        "X-Workspace-ID": workspaceId,
        "Content-Type": "multipart/form-data",
      },
      onUploadProgress: (e) => {
        if (onUploadProgress && e.total) {
          onUploadProgress(Math.round((e.loaded / e.total) * 100));
        }
      },
    });
  },
  chat: (
    workspaceId: string,
    meetingId: string,
    body: { question: string; history?: Array<{ role: string; content: string }> }
  ) => api.post(`/meetings/${meetingId}/chat`, body, wsHeader(workspaceId)),
};

// ── Employees ─────────────────────────────────────────────────────────────────
export const employeeApi = {
  list: (workspaceId: string) => api.get("/employees", wsHeader(workspaceId)),
  create: (workspaceId: string, body: { name: string; email: string; department?: string }) =>
    api.post("/employees", body, wsHeader(workspaceId)),
  remove: (workspaceId: string, id: string) =>
    api.delete(`/employees/${id}`, wsHeader(workspaceId)),
  importFile: (workspaceId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post("/employees/import", form, {
      headers: {
        "X-Workspace-ID": workspaceId,
        "Content-Type": "multipart/form-data",
      },
    });
  },
};
