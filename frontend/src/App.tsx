import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { AppShell } from "./components/layout/AppShell";
import DashboardPage from "./pages/DashboardPage";
import LoginPage from "./pages/LoginPage";
import { Placeholder } from "./pages/Placeholder";
import RegisterPage from "./pages/RegisterPage";

// /new, /datasets and /settings are placeholders until Task 13.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/new" element={<Placeholder title="New analysis" />} />
          <Route path="/datasets" element={<Placeholder title="Datasets" />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/settings" element={<Placeholder title="Settings & Privacy" />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/new" replace />} />
    </Routes>
  );
}
