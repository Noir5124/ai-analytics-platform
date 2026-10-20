import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { AppShell } from "./components/layout/AppShell";
import AnalyzePage from "./pages/AnalyzePage";
import DashboardPage from "./pages/DashboardPage";
import DatasetsPage from "./pages/DatasetsPage";
import LoginPage from "./pages/LoginPage";
import NewAnalysisPage from "./pages/NewAnalysisPage";
import RegisterPage from "./pages/RegisterPage";
import RolesReviewPage from "./pages/RolesReviewPage";
import RunPage from "./pages/RunPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/new" element={<NewAnalysisPage />} />
          <Route path="/datasets" element={<DatasetsPage />} />
          <Route path="/datasets/:id/roles" element={<RolesReviewPage />} />
          <Route path="/datasets/:id/analyze" element={<AnalyzePage />} />
          <Route path="/runs/:id" element={<RunPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/new" replace />} />
    </Routes>
  );
}
