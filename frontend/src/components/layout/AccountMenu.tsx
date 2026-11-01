import { ChevronDown, LogOut, Settings } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthProvider";
import { Menu } from "../ui/Menu";

export function AccountMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const initial = (user?.full_name || user?.email || "?").charAt(0).toUpperCase();

  return (
    <Menu
      label="Account menu"
      align="right"
      trigger={
        <span className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-sm font-medium text-on-primary" aria-hidden="true">
            {initial}
          </span>
          <span className="hidden max-w-[10rem] truncate text-sm font-medium text-ink sm:block">{user?.full_name}</span>
          <ChevronDown className="h-4 w-4 text-ink-3" aria-hidden="true" />
        </span>
      }
      items={[
        { id: "settings", label: "Settings and privacy", icon: Settings, onSelect: () => navigate("/settings") },
        { id: "logout", label: "Log out", icon: LogOut, separatorBefore: true, onSelect: () => void logout() },
      ]}
    />
  );
}
