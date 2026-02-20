import { requestPermission, messaging } from "./firebase";
import { onMessage } from "firebase/messaging";
import { useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";

// Pages
import SecurityChatbot from "./pages/SecurityChatbot";
import SecurityRecommendations from "./pages/SecurityRecommendations";
import ConnectedDevices from "./pages/ConnectedDevices";
import Setup2FA from "./pages/Setup2FA";
import TransactionBlocked from "./pages/TransactionBlocked";
import SecurityWarning from "./pages/SecurityWarning";
import UPIPayment from "./pages/UPIPayment";
import PaymentSuccess from "./pages/PaymentSuccess";
import TransactionRiskDetails from "./pages/TransactionRiskDetails";
import Safety from "./pages/Safety";
import PrivacySettings from "./pages/PrivacySettings";
import FraudAnalytics from "./pages/FraudAnalytics";
import TransactionHistory from "./pages/TransactionHistory";
import SafetyCircle from "./pages/SafetyCircle";
import PaymentRequestsPage from "./pages/PaymentRequestsPage";
import SendPaymentRequestPage from "./pages/SendPaymentRequestPage";

// Auth pages
import LoginPage from "./pages/auth/LoginPage";
import RegisterPage from "./pages/auth/RegisterPage";
import UnauthorizedPage from "./pages/auth/UnauthorizedPage";
import ProfilePage from "./pages/auth/ProfilePage";

// Admin pages
import UserManagementPage from "./pages/admin/UserManagementPage";
import RiskManagementPanel from "./pages/admin/RiskManagementPanel";
import AdminDashboard from "./pages/admin/AdminDashboard";

// Components
import Header from "./components/Header";
import ProtectedRoute from "./components/ProtectedRoute";

// Contexts (for RoleBasedRedirect)
import { useAuth } from "./context/AuthContext";

// Role-based redirect component - redirects to login if not authenticated
function RoleBasedRedirect() {
  const { user, isAuthenticated, loading } = useAuth();
  
  // Wait for auth to finish loading
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }
  
  // If not logged in, redirect to login page
  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }
  
  // If admin, go to admin dashboard
  if (user?.role === "admin") {
    return <Navigate to="/admin/dashboard" replace />;
  }
  
  // Regular user goes to payment page
  return <UPIPayment />;
}

// Contexts
import { AuthProvider } from "./context/AuthContext";
import { TransactionProvider } from "./context/TransactionContext";

function App() {
  useEffect(() => {
    // A. Ask for permission and get the token
    const setupNotifications = async () => {
      const token = await requestPermission();

      if (token) {
        console.log("Got FCM Token:", token);
        // TODO: Send this token to your Backend to save it to the User's profile
        // Example:
        // axios.post('http://localhost:5000/api/auth/update-fcm-token', { fcmToken: token }, { headers: { Authorization: `Bearer ${userToken}` }});
      }
    };

    setupNotifications();

    // B. Listen for messages when the app is open (Foreground)
    // Inside your useEffect in App.jsx
    const unsubscribe = onMessage(messaging, (payload) => {
      console.log('Foreground Message received:', payload);

      // Custom logic for Circle Alerts
      if (payload.data?.type === 'CIRCLE_THREAT') {
        alert(`🛡️ CIRCLE SAFETY ALERT: A member of your trusted circle reported ${payload.data.payeeName}. Be careful!`);
      } else {
        // Your existing generic alert
        alert(`🚨 ${payload.notification.title}: ${payload.notification.body}`);
      }
    });

    return () => unsubscribe(); // Cleanup
  }, []);

  return (
    <AuthProvider>
      <TransactionProvider>
        <BrowserRouter>
          <Header />
          <Routes>
            {/* Authentication Routes */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/unauthorized" element={<UnauthorizedPage />} />

            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <ProfilePage />
                </ProtectedRoute>
              }
            />

            <Route
              path="/admin/users"
              element={
                <ProtectedRoute allowedRoles={["admin"]}>
                  <UserManagementPage />
                </ProtectedRoute>
              }
            />

            <Route
              path="/admin/risk-management"
              element={
                <ProtectedRoute allowedRoles={["admin"]}>
                  <RiskManagementPanel />
                </ProtectedRoute>
              }
            />

            <Route
              path="/admin/dashboard"
              element={
                <ProtectedRoute allowedRoles={["admin"]}>
                  <AdminDashboard />
                </ProtectedRoute>
              }
            />

            {/* Main Landing */}
            <Route path="/" element={<RoleBasedRedirect />} />
            <Route path="/security-warning" element={<SecurityWarning />} />
            <Route path="/chatbot" element={<SecurityChatbot />} />

            {/* Security & Recommendations */}
            <Route path="/recommendations" element={<SecurityRecommendations />} />
            <Route
              path="/connected-devices"
              element={
                <ProtectedRoute>
                  <ConnectedDevices />
                </ProtectedRoute>
              }
            />
            <Route
              path="/setup-2fa"
              element={
                <ProtectedRoute>
                  <Setup2FA />
                </ProtectedRoute>
              }
            />
            <Route path="/safety" element={<Safety />} />
            <Route path="/privacy-settings" element={<PrivacySettings />} />

            {/* Analytics */}
            <Route
              path="/fraud-analytics"
              element={
                <ProtectedRoute allowedRoles={["admin"]}>
                  <FraudAnalytics />
                </ProtectedRoute>
              }
            />

            {/* History */}
            <Route
              path="/transaction-history"
              element={
                <ProtectedRoute>
                  <TransactionHistory />
                </ProtectedRoute>
              }
            />

            {/* Transaction Flow */}
            <Route path="/payment" element={<UPIPayment />} />
            <Route path="/payment-success" element={<PaymentSuccess />} />
            <Route path="/blocked" element={<TransactionBlocked />} />
            <Route path="/risk-details" element={<TransactionRiskDetails />} />
            {/* Add this inside the <Routes> block */}
            <Route
              path="/safety-circle"
              element={
                <ProtectedRoute>
                  <SafetyCircle />
                </ProtectedRoute>
              }
            />
            
            <Route
              path="/payment-requests"
              element={
                <ProtectedRoute>
                  <PaymentRequestsPage />
                </ProtectedRoute>
              }
            />
            
            <Route
              path="/send-payment-request"
              element={
                <ProtectedRoute>
                  <SendPaymentRequestPage />
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </TransactionProvider>
    </AuthProvider>
  );
}

export default App;
