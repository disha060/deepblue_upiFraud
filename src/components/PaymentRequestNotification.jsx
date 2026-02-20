import { useState, useEffect } from 'react';
import { Bell, Clock, CheckCircle, XCircle, AlertTriangle, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';

const PaymentRequestNotification = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const { token } = useAuth();
  const navigate = useNavigate();

  // Fetch pending payment requests
  const fetchPaymentRequests = async () => {
    if (!token) return;
    
    try {
      setLoading(true);
      const response = await fetch('http://localhost:5000/api/payment-requests/pending', {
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

  // Fetch unread count
  const fetchUnreadCount = async () => {
    if (!token) return;
    
    try {
      const response = await fetch('http://localhost:5000/api/payment-requests/unread-count', {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });
      
      const data = await response.json();
      if (data.success) {
        setUnreadCount(data.count);
      }
    } catch (err) {
      console.error('Error fetching unread count:', err);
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
        fetchUnreadCount();
      }
    } catch (err) {
      console.error('Error responding to request:', err);
    }
  };

  useEffect(() => {
    if (token) {
      fetchPaymentRequests();
      fetchUnreadCount();
    }
  }, [token]);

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
    <div className="relative">
      <button
        onClick={() => {
          setIsOpen(!isOpen);
          if (!isOpen) {
            fetchPaymentRequests(); // Refresh when opening
          }
        }}
        className="relative p-2 rounded-full hover:bg-gray-100 transition-colors"
        aria-label="Payment requests"
      >
        <Bell size={20} />
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 bg-red-500 text-white text-xs rounded-full h-5 w-5 flex items-center justify-center">
            {unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div className="absolute right-0 mt-2 w-80 bg-white rounded-lg shadow-lg border z-50 max-h-96 overflow-hidden">
          <div className="p-4 border-b">
            <h3 className="font-semibold text-gray-900 flex items-center">
              <Clock className="mr-2" size={18} />
              Payment Requests
              {unreadCount > 0 && (
                <span className="ml-2 bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded-full">
                  {unreadCount} pending
                </span>
              )}
            </h3>
          </div>

          <div className="max-h-80 overflow-y-auto">
            {loading ? (
              <div className="p-4 text-center text-gray-500">
                Loading payment requests...
              </div>
            ) : error ? (
              <div className="p-4 text-center text-red-500">
                Error: {error}
              </div>
            ) : requests.length === 0 ? (
              <div className="p-4 text-center text-gray-500">
                No pending payment requests
              </div>
            ) : (
              <div className="divide-y">
                {requests.map(request => (
                  <div key={request._id} className="p-4 hover:bg-gray-50">
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1">
                          <RiskIcon level={request.riskLevel} />
                          <span className="font-medium text-gray-900 truncate">
                            {request.senderVPA}
                          </span>
                          <RiskBadge level={request.riskLevel} />
                        </div>
                        
                        <div className="text-sm text-gray-600 mb-2">
                          <span className="font-semibold">₹{request.amount.toLocaleString()}</span>
                          {request.description && (
                            <p className="mt-1 text-xs text-gray-500 truncate">{request.description}</p>
                          )}
                        </div>

                        {request.fraudAnalysis?.isSuspicious && (
                          <div className="flex items-center text-xs text-red-600 bg-red-50 p-2 rounded mb-2">
                            <AlertTriangle size={12} className="mr-1" />
                            <span>{request.fraudAnalysis.reason}</span>
                          </div>
                        )}

                        <div className="text-xs text-gray-400">
                          {new Date(request.requestedAt).toLocaleString()}
                        </div>
                      </div>
                    </div>

                    <div className="flex gap-2 mt-3">
                      <button
                        onClick={() => respondToRequest(request._id, 'accept')}
                        className="flex-1 bg-green-100 hover:bg-green-200 text-green-800 py-2 px-3 rounded text-sm font-medium transition-colors"
                      >
                        Accept
                      </button>
                      <button
                        onClick={() => respondToRequest(request._id, 'reject')}
                        className="flex-1 bg-red-100 hover:bg-red-200 text-red-800 py-2 px-3 rounded text-sm font-medium transition-colors"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="p-3 border-t bg-gray-50 text-center">
            <button
              onClick={() => {
                navigate('/payment-requests');
                setIsOpen(false);
              }}
              className="text-blue-600 hover:text-blue-800 text-sm font-medium"
            >
              View All Requests
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default PaymentRequestNotification;