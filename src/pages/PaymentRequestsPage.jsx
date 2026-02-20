import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Shield, Clock, CheckCircle, XCircle, AlertTriangle, RotateCcw, Check, X, Lock, Eye, EyeOff, Send } from 'lucide-react';
import TwoFactorPrompt from '../components/TwoFactorPrompt';
import Countdown from '../components/Countdown';

const PaymentRequestsPage = () => {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all'); // all, pending, accepted, rejected
  const [showPasswordModal, setShowPasswordModal] = useState(false);
  const [selectedRequest, setSelectedRequest] = useState(null);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [processError, setProcessError] = useState(null);
  // 2FA state for HIGH/CRITICAL risk transactions
  const [show2FA, setShow2FA] = useState(false);
  const [pendingHighRiskRequest, setPendingHighRiskRequest] = useState(null);
  const [twoFactorCodeForPayment, setTwoFactorCodeForPayment] = useState(null);
  const { token, user } = useAuth();
  const navigate = useNavigate();

  // Fetch all payment requests
  const fetchPaymentRequests = async () => {
    if (!token) return;
    
    try {
      setLoading(true);
      setError(null);
      
      const response = await fetch(`http://localhost:5000/api/payment-requests?filter=${filter}`, {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });
      
      const data = await response.json();
      if (data.success) {
        setRequests(data.requests);
      } else {
        setError(data.message || 'Failed to fetch payment requests');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Respond to a payment request
  const respondToRequest = async (requestId, action) => {
    if (!token) return;
    
    try {
      const response = await fetch(`http://localhost:5000/api/payment-requests/${requestId}/respond`, {
        method: 'PUT',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ action })
      });
      
      const data = await response.json();
      if (data.success) {
        // Refresh the list
        fetchPaymentRequests();
      }
    } catch (err) {
      console.error('Error responding to request:', err);
    }
  };

  // Show password modal for payment processing
  const showPasswordModalForRequest = (request) => {
    setSelectedRequest(request);
    setPassword('');
    setProcessError(null);
    setShowPasswordModal(true);
  };

  // Process payment from accepted request
  const processPaymentFromRequest = async () => {
    if (!selectedRequest || !password || typeof password !== 'string' || !password.trim()) return;
    
    setProcessing(true);
    setProcessError(null);
    
    try {
      const response = await fetch(`http://localhost:5000/api/payment-requests/${selectedRequest._id}/process-payment`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ password, twoFactorCode: twoFactorCodeForPayment })
      });
      
      const data = await response.json();
      
      if (data.success) {
        // Close modal and refresh requests
        setShowPasswordModal(false);
        setPassword('');
        setSelectedRequest(null);
        setShow2FA(false);
        setPendingHighRiskRequest(null);
        setTwoFactorCodeForPayment(null);
        fetchPaymentRequests();
        alert('Payment processed successfully!');
      } else {
        if (data.requiresTwoFactor) {
          setShow2FA(true);
          setPendingHighRiskRequest(selectedRequest);
        }
        setProcessError(data.message || 'Failed to process payment');
      }
    } catch (err) {
      console.error('Error processing payment:', err);
      setProcessError('Network error. Please try again.');
    } finally {
      setProcessing(false);
    }
  };

  // Handle 2FA verification for high risk transactions
  const handle2FAVerify = async (code, useBackup) => {
    try {
      if (pendingHighRiskRequest) {
        setTwoFactorCodeForPayment(code);
        await processHighRiskTransaction();
        setShow2FA(false); // Close 2FA modal on success
      }
    } catch (err) {
      throw new Error(err.message || '2FA verification failed');
    }
  };

  // Handle accept with payment processing
  const handleAcceptWithPayment = async (request) => {
    // Check if this is a MEDIUM, HIGH or CRITICAL risk transaction
    const isHighRisk = ['MEDIUM', 'HIGH', 'CRITICAL'].includes(request.riskLevel);
    
    if (isHighRisk) {
      // For HIGH/CRITICAL risk, require 2FA first
      setPendingHighRiskRequest(request);
      setShow2FA(true);
      return;
    }
    
    // For LOW risk, proceed normally
    // First accept the request
    try {
      const response = await fetch(`http://localhost:5000/api/payment-requests/${request._id}/respond`, {
        method: 'PUT',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ action: 'accept' })
      });
      
      const data = await response.json();
      if (data.success) {
        // Then show password modal for payment processing
        showPasswordModalForRequest(request);
      } else {
        console.error('Failed to accept request:', data.message);
      }
    } catch (err) {
      console.error('Error accepting request:', err);
    }
  };

  // Handle 2FA cancel
  const handle2FACancel = () => {
    setShow2FA(false);
    setPendingHighRiskRequest(null);
  };

  // Process high risk transaction after 2FA verification
  const processHighRiskTransaction = async () => {
    if (!pendingHighRiskRequest) return;
    
    try {
      const response = await fetch(`http://localhost:5000/api/payment-requests/${pendingHighRiskRequest._id}/respond`, {
        method: 'PUT',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ action: 'accept' })
      });
      
      const data = await response.json();
      if (data.success) {
        // Show password modal after accepting
        showPasswordModalForRequest(pendingHighRiskRequest);
      } else if (data.message === 'Payment request not found or already responded to') {
        // If the request was already accepted, we can proceed
        showPasswordModalForRequest(pendingHighRiskRequest);
      } else {
        console.error('Failed to accept request:', data.message);
      }
    } catch (err) {
      console.error('Error accepting request:', err);
    }
  };

  useEffect(() => {
    fetchPaymentRequests();
  }, [token, filter]);

  const isExpired = (request) => {
    return new Date(request.expiresAt) < new Date();
  }

  // Risk level badge component
  const RiskBadge = ({ level }) => {
    const styles = {
      LOW: 'bg-green-100 text-green-800',
      MEDIUM: 'bg-yellow-100 text-yellow-800',
      HIGH: 'bg-orange-100 text-orange-800',
      CRITICAL: 'bg-red-100 text-red-800'
    };
    
    return (
      <span className={`px-2 py-1 rounded-full text-xs font-medium ${styles[level] || styles.LOW}`}>
        {level}
      </span>
    );
  };

  // Status badge component
  const StatusBadge = ({ status }) => {
    const styles = {
      pending: 'bg-blue-100 text-blue-800',
      accepted: 'bg-green-100 text-green-800',
      rejected: 'bg-red-100 text-red-800',
      expired: 'bg-gray-100 text-gray-800',
      cancelled: 'bg-gray-100 text-gray-800'
    };
    
    return (
      <span className={`px-2 py-1 rounded-full text-xs font-medium ${styles[status] || styles.pending}`}>
        {status.charAt(0).toUpperCase() + status.slice(1)}
      </span>
    );
  };

  // Risk icon component
  const RiskIcon = ({ level }) => {
    const icons = {
      LOW: <CheckCircle className="text-green-500" size={16} />,
      MEDIUM: <AlertTriangle className="text-yellow-500" size={16} />,
      HIGH: <AlertTriangle className="text-orange-500" size={16} />,
      CRITICAL: <XCircle className="text-red-500" size={16} />
    };
    
    return icons[level] || icons.LOW;
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-6xl mx-auto px-4 py-8">
        <div className="flex justify-between items-start mb-8">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 flex items-center">
              <Clock className="mr-3 text-blue-600" size={32} />
              Payment Requests
            </h1>
            <p className="text-gray-600 mt-2">
              Manage incoming payment requests to your UPI ID
            </p>
          </div>
          <button
            onClick={() => navigate('/send-payment-request')}
            className="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg transition-colors"
          >
            <Send size={18} />
            Send Request
          </button>
        </div>

        {/* Filters */}
        <div className="bg-white rounded-lg shadow-sm border p-6 mb-6">
          <div className="flex flex-wrap gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Filter by Status</label>
              <select
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                className="border border-gray-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="all">All Requests</option>
                <option value="pending">Pending</option>
                <option value="accepted">Accepted</option>
                <option value="rejected">Rejected</option>
                <option value="expired">Expired</option>
              </select>
            </div>
          </div>
        </div>

        {loading ? (
          <div className="bg-white rounded-lg shadow-sm border p-8 text-center">
            <RotateCcw className="animate-spin mx-auto text-gray-400 mb-4" size={24} />
            <p className="text-gray-600">Loading payment requests...</p>
          </div>
        ) : error ? (
          <div className="bg-white rounded-lg shadow-sm border p-8 text-center">
            <XCircle className="mx-auto text-red-500 mb-4" size={24} />
            <p className="text-red-600 mb-2">Error loading payment requests</p>
            <p className="text-gray-600 text-sm">{error}</p>
          </div>
        ) : requests.length === 0 ? (
          <div className="bg-white rounded-lg shadow-sm border p-8 text-center">
            <Clock className="mx-auto text-gray-400 mb-4" size={24} />
            <p className="text-gray-600">No payment requests found</p>
          </div>
        ) : (
          <div className="space-y-4">
            {requests.map(request => (
              <div key={request._id} className={`bg-white rounded-lg shadow-sm border p-6 hover:shadow-md transition-shadow ${isExpired(request) && request.status === 'pending' ? 'opacity-60' : ''}`}>
                <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-3">
                      <RiskIcon level={request.riskLevel} />
                      <h3 className="text-lg font-semibold text-gray-900">{request.senderVPA}</h3>
                      <RiskBadge level={request.riskLevel} />
                      <StatusBadge status={isExpired(request) && request.status === 'pending' ? 'expired' : request.status} />
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                      <div>
                        <p className="text-sm text-gray-600">Amount</p>
                        <p className="text-xl font-bold text-gray-900">₹{request.amount.toLocaleString()}</p>
                      </div>
                      
                      <div>
                        <p className="text-sm text-gray-600">Requested At</p>
                        <p className="text-gray-900">{new Date(request.requestedAt).toLocaleString()}</p>
                      </div>

                      {request.expiresAt && request.status === 'pending' && !isExpired(request) && (
                        <div>
                          <p className="text-sm text-gray-600">Time Remaining</p>
                          <p className="text-gray-900"><Countdown expiryDate={request.expiresAt} /></p>
                        </div>
                      )}

                      {request.respondedAt && (
                        <div>
                          <p className="text-sm text-gray-600">Responded At</p>
                          <p className="text-gray-900">{new Date(request.respondedAt).toLocaleString()}</p>
                        </div>
                      )}
                    </div>

                    {request.description && (
                      <div className="mb-4">
                        <p className="text-sm text-gray-600">Description</p>
                        <p className="text-gray-900">{request.description}</p>
                      </div>
                    )}

                    {request.fraudAnalysis?.isSuspicious && (
                      <div className="flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded-lg mb-4">
                        <AlertTriangle size={16} className="text-red-600 mt-0.5 flex-shrink-0" />
                        <div>
                          <p className="text-sm font-medium text-red-800">Potentially Suspicious</p>
                          <p className="text-xs text-red-700">{request.fraudAnalysis.reason}</p>
                        </div>
                      </div>
                    )}

                    {request.senderRiskProfile && (
                      <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg">
                        <h4 className="text-sm font-semibold text-blue-800 mb-2">Sender Risk Profile</h4>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
                          <div>
                            <p className="text-gray-600">Previous flagged requests</p>
                            <p className="font-bold text-gray-900">{request.senderRiskProfile.riskProfile.flaggedRequests}</p>
                          </div>
                          <div>
                            <p className="text-gray-600">Connected to suspicious devices</p>
                            <p className="font-bold text-gray-900">{request.senderRiskProfile.details.connectedDevices.isShared ? 'Yes' : 'No'}</p>
                          </div>
                          <div>
                            <p className="text-gray-600">Graph risk level</p>
                            <p className="font-bold text-gray-900">{request.senderRiskProfile.riskProfile.graphRisk.riskLevel}</p>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {request.status === 'pending' && (
                    <div className="flex flex-col gap-2 min-w-fit">
                      <button
                        onClick={() => handleAcceptWithPayment(request)}
                        disabled={isExpired(request)}
                        className="flex items-center gap-2 bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        <Check size={16} />
                        Accept & Pay
                      </button>
                      <button
                        onClick={() => respondToRequest(request._id, 'reject')}
                        disabled={isExpired(request)}
                        className="flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        <X size={16} />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Password Modal for Payment Processing */}
      {showPasswordModal && selectedRequest && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-gray-900">Process Payment</h3>
              <button 
                onClick={() => {
                  setShowPasswordModal(false);
                  setPassword('');
                  setSelectedRequest(null);
                  setProcessError(null);
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X size={20} />
              </button>
            </div>
            
            <div className="mb-4 p-3 bg-blue-50 rounded-lg">
              <p className="text-sm font-medium text-blue-800">Processing payment:</p>
              <p className="text-lg font-bold text-gray-900">₹{selectedRequest.amount.toLocaleString()}</p>
              <p className="text-sm text-gray-600">To: {selectedRequest.senderVPA}</p>
            </div>
            
            <div className="mb-4">
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Enter Password to Confirm Payment
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 pr-10 focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  placeholder="Enter your password"
                  disabled={processing}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 transform -translate-y-1/2 text-gray-500"
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            
            {processError && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg">
                <p className="text-sm text-red-700">{processError}</p>
              </div>
            )}
            
            <div className="flex gap-3">
              <button
                onClick={() => {
                  setShowPasswordModal(false);
                  setPassword('');
                  setSelectedRequest(null);
                  setProcessError(null);
                }}
                className="flex-1 px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors"
                disabled={processing}
              >
                Cancel
              </button>
              <button
                onClick={() => processPaymentFromRequest()}
                disabled={processing || !password.trim()}
                className="flex-1 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center"
              >
                {processing ? (
                  <>
                    <RotateCcw className="animate-spin mr-2" size={16} />
                    Processing...
                  </>
                ) : (
                  <>
                    <Lock size={16} className="mr-2" />
                    Confirm Payment
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 2FA Prompt for HIGH/CRITICAL Risk Transactions */}
      {show2FA && (
        <TwoFactorPrompt 
          onVerify={async (code, useBackup) => {
            await handle2FAVerify(code, useBackup);
          }}
          onCancel={handle2FACancel}
        />
      )}
    </div>
  );
};

export default PaymentRequestsPage;
