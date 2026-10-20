import { Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";

// Protected placeholders; the app shell and real pages arrive in Tasks 12-13.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<main className="p-8">Home</main>} />
        <Route path="/new" element={<main className="p-8">New analysis</main>} />
      </Route>
    </Routes>
  );
}
