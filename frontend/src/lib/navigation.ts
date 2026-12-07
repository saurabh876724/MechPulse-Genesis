import type { LucideIcon } from "lucide-react";
import {
  Activity,
  AlertTriangle,
  Bot,
  Cpu,
  FileText,
  Gauge,
  LayoutDashboard,
  Settings,
  ShieldAlert,
  Wrench,
} from "lucide-react";

export interface PageDefinition {
  path: string;
  title: string;
  icon: LucideIcon;
  group: string;
}

export const PAGES: PageDefinition[] = [
  { path: "/", title: "Overview", icon: LayoutDashboard, group: "Operate" },
  { path: "/machines", title: "Machines", icon: Cpu, group: "Operate" },
  { path: "/monitoring", title: "Live Monitoring", icon: Activity, group: "Operate" },
  { path: "/prediction", title: "Failure Prediction", icon: Gauge, group: "Intelligence" },
  { path: "/anomalies", title: "Anomaly Detection", icon: ShieldAlert, group: "Intelligence" },
  { path: "/alerts", title: "Alerts", icon: AlertTriangle, group: "Intelligence" },
  { path: "/maintenance", title: "Maintenance", icon: Wrench, group: "Intelligence" },
  { path: "/assistant", title: "AI Assistant", icon: Bot, group: "Knowledge" },
  { path: "/reports", title: "Reports", icon: FileText, group: "Knowledge" },
  { path: "/settings", title: "Settings", icon: Settings, group: "System" },
];

export const PAGE_GROUPS = ["Operate", "Intelligence", "Knowledge", "System"];
