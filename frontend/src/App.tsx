import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { AlertsPage } from "./pages/Alerts";
import { AnomaliesPage } from "./pages/Anomalies";
import { AssistantPage } from "./pages/Assistant";
import { MachineDetailPage } from "./pages/MachineDetail";
import { MachinesPage } from "./pages/Machines";
import { MaintenancePage } from "./pages/Maintenance";
import { MonitoringPage } from "./pages/Monitoring";
import { NotFoundPage } from "./pages/NotFound";
import { OverviewPage } from "./pages/Overview";
import { PredictionPage } from "./pages/Prediction";
import { ReportsPage } from "./pages/Reports";
import { SettingsPage } from "./pages/Settings";

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/machines" element={<MachinesPage />} />
        <Route path="/machines/:machineId" element={<MachineDetailPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/prediction" element={<PredictionPage />} />
        <Route path="/anomalies" element={<AnomaliesPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/maintenance" element={<MaintenancePage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </AppShell>
  );
}
