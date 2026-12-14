import Briefing from "./pages/Briefing";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { useAuth } from "./lib/auth";
import AIAssistant from "./pages/AIAssistant";
import { AuditLog, SystemSettings, UsersPage } from "./pages/Admin";
import Analytics from "./pages/Analytics";
import Campaigns from "./pages/Campaigns";
import Contents from "./pages/Contents";
import CustomerDetail from "./pages/CustomerDetail";
import Customers from "./pages/Customers";
import Dashboard from "./pages/Dashboard";
import DataUpload from "./pages/DataUpload";
import Duplicates from "./pages/Duplicates";
import Inbox from "./pages/Inbox";
import Integrations from "./pages/Integrations";
import Login from "./pages/Login";
import PerformanceDetail from "./pages/PerformanceDetail";
import Performances from "./pages/Performances";
import Reservations from "./pages/Reservations";
import Segments from "./pages/Segments";
import Social from "./pages/Social";
import Tasks from "./pages/Tasks";

function Protected() {
  const { me, loading } = useAuth();
  if (loading) return <Loading />;
  if (!me) return <Navigate to="/login" replace />;
  return <Layout />;
}

function ManagementOnly({ children }: { children: JSX.Element }) {
  const { me, can } = useAuth();
  return me?.role === "admin" && can("dashboard.view") ? children : <Navigate to="/tasks" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Protected />}>
        <Route index element={<ManagementOnly><Dashboard /></ManagementOnly>} />
        <Route path="briefing" element={<ManagementOnly><Briefing /></ManagementOnly>} />
        <Route path="customers" element={<Customers />} />
        <Route path="customers/duplicates" element={<Duplicates />} />
        <Route path="customers/:id" element={<CustomerDetail />} />
        <Route path="segments" element={<Segments />} />
        <Route path="inbox" element={<Inbox />} />
        <Route path="reservations" element={<Reservations />} />
        <Route path="performances" element={<Performances />} />
        <Route path="performances/:id" element={<PerformanceDetail />} />
        <Route path="tasks" element={<Tasks />} />
        <Route path="social" element={<Social />} />
        <Route path="contents" element={<Contents />} />
        <Route path="campaigns" element={<Campaigns />} />
        <Route path="analytics" element={<ManagementOnly><Analytics /></ManagementOnly>} />
        <Route path="ai" element={<ManagementOnly><AIAssistant /></ManagementOnly>} />
        <Route path="integrations" element={<Integrations />} />
        <Route path="imports" element={<DataUpload />} />
        <Route path="admin/users" element={<UsersPage />} />
        <Route path="admin/settings" element={<SystemSettings />} />
        <Route path="admin/audit" element={<AuditLog />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
