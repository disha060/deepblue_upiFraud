import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { 
  Send, ArrowLeft, DollarSign, User, 
  FileText, CheckCircle, XCircle, AlertTriangle,
  Clock, Shield
} from 'lucide-react';

const SendPaymentRequestPage = () => {
  const [recipientVPA, setRecipientVPA] = useState('');
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const { token, user } = useAuth();
  const navigate = useNavigate();

  // Get the sender's VPA (their own UPI ID)
  const senderVPA = user?.upiId || user?.profile?.upiId || `${user?.username}@bank`;

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!recipientVPA || !amount) {
      setError('Please enter recipient VPA and amount');
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await fetch('http://localhost:5000/api/payment-requests', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          recipientVPA: recipientVPA.toLowerCase(),
          senderVPA: senderVPA.toLowerCase(),
          amount: parseFloat(amount),
          description: description
        })
      });

      const data = await response.json();

      if (data.success) {
        setResult({
          success: true,
          request: data.request,
          message: 'Payment request sent successfully!'
        });
      } else {
        setError(data.message || 'Failed to send payment request');
      }
    } catch (err) {
      setError(err.message || 'Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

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

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-2xl mx-auto px-4 py-8">
        {/* Header */}
        <div className="mb-8">
          <button 
            onClick={() => navigate(-1)}
            className="flex items-center text-gray-600 hover:text-gray-900 mb-4"
          >
            <ArrowLeft size={20} className="mr-2" />
            Back
          </button>
          <h1 className="text-3xl font-bold text-gray-900 flex items-center">
            <Send className="mr-3 text-blue-600" size={32} />
            Send Payment Request
          </h1>
          <p className="text-gray-600 mt-2">
            Request money from another UPI user
          </p>
        </div>

        {/* Info Card */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6">
          <div className="flex items-start gap-3">
            <Shield className="text-blue-600 mt-1" size={20} />
            <div>
              <p className="font-medium text-blue-900">Your UPI ID</p>
              <p className="text-blue-800">{senderVPA}</p>
              <p className="text-sm text-blue-700 mt-1">
                Requests will be sent from this ID
              </p>
            </div>
          </div>
        </div>

        {/* Result Card */}
        {result && (
          <div className="bg-green-50 border border-green-200 rounded-lg p-4 mb-6">
            <div className="flex items-start gap-3">
              <CheckCircle className="text-green-600 mt-1" size={20} />
              <div className="flex-1">
                <p className="font-medium text-green-900">{result.message}</p>
                <div className="mt-3 p-3 bg-white rounded-lg">
                  <div className="grid grid-cols-2 gap-2 text-sm">
                    <div>
                      <p className="text-gray-500">To:</p>
                      <p className="font-medium">{result.request.recipientVPA}</p>
                    </div>
                    <div>
                      <p className="text-gray-500">Amount:</p>
                      <p className="font-medium">₹{result.request.amount}</p>
                    </div>
                    <div>
                      <p className="text-gray-500">Risk Level:</p>
                      <RiskBadge level={result.request.riskLevel} />
                    </div>
                    <div>
                      <p className="text-gray-500">Status:</p>
                      <span className="px-2 py-1 rounded-full text-xs font-medium bg-yellow-100 text-yellow-800">
                        Pending
                      </span>
                    </div>
                  </div>
                </div>
                <button
                  onClick={() => {
                    setResult(null);
                    setRecipientVPA('');
                    setAmount('');
                    setDescription('');
                  }}
                  className="mt-3 text-sm text-blue-600 hover:text-blue-800"
                >
                  Send another request
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Error Card */}
        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-6">
            <div className="flex items-start gap-3">
              <XCircle className="text-red-600 mt-1" size={20} />
              <div>
                <p className="font-medium text-red-900">Error</p>
                <p className="text-red-700">{error}</p>
              </div>
            </div>
          </div>
        )}

        {/* Form */}
        <div className="bg-white rounded-lg shadow-sm border p-6">
          <form onSubmit={handleSubmit} className="space-y-6">
            {/* Recipient VPA */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Recipient UPI ID
              </label>
              <div className="relative">
                <User className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400" size={20} />
                <input
                  type="text"
                  value={recipientVPA}
                  onChange={(e) => setRecipientVPA(e.target.value)}
                  placeholder="e.g., disha@bank"
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  disabled={loading}
                />
              </div>
            </div>

            {/* Amount */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Amount (₹)
              </label>
              <div className="relative">
                <DollarSign className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400" size={20} />
                <input
                  type="number"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder="Enter amount"
                  min="1"
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  disabled={loading}
                />
              </div>
            </div>

            {/* Description */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Description (Optional)
              </label>
              <div className="relative">
                <FileText className="absolute left-3 top-3 text-gray-400" size={20} />
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="e.g., For dinner, Rent, etc."
                  rows={3}
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 resize-none"
                  disabled={loading}
                />
              </div>
            </div>

            {/* Info */}
            <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3">
              <div className="flex items-start gap-2">
                <AlertTriangle className="text-yellow-600 mt-0.5" size={16} />
                <p className="text-sm text-yellow-800">
                  The recipient will see a payment request and can choose to accept or reject it. 
                  A risk analysis will be performed on the request.
                </p>
              </div>
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={loading || !recipientVPA || !amount}
              className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white py-3 px-4 rounded-lg font-medium flex items-center justify-center gap-2 transition-colors"
            >
              {loading ? (
                <>
                  <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white"></div>
                  Sending...
                </>
              ) : (
                <>
                  <Send size={20} />
                  Send Payment Request
                </>
              )}
            </button>
          </form>
        </div>

        {/* Tips */}
        <div className="mt-6 bg-white rounded-lg shadow-sm border p-4">
          <h3 className="font-medium text-gray-900 mb-3 flex items-center gap-2">
            <Clock size={18} className="text-gray-500" />
            Tips
          </h3>
          <ul className="text-sm text-gray-600 space-y-2">
            <li>• Make sure the recipient's UPI ID is correct</li>
            <li>• Add a clear description so the recipient knows what the request is for</li>
            <li>• The request expires in 24 hours if not responded to</li>
          </ul>
        </div>
      </div>
    </div>
  );
};

export default SendPaymentRequestPage;
