import { Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./auth/ProtectedRoute";

// Placeholders: real pages arrive in Task 11.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<main className="p-8">Login</main>} />
      <Route path="/register" element={<main className="p-8">Register</main>} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<main className="p-8">Home</main>} />
      </Route>
    </Routes>
  );
}
