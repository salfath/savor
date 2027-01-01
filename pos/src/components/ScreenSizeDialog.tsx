import { Monitor, Smartphone, ExternalLink } from 'lucide-react';
import { Button } from '@ury/ui';

const ScreenSizeDialog = () => {
  const handleSwitchToVersion1 = () => {
    // Get the current domain and open /urypos in a new tab
    const currentDomain = window.location.origin;
    window.open(`${currentDomain}/pos/order`, '_blank');
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-8 max-w-md w-full mx-4 shadow-xl">
        <div className="text-center">
          {/* Icon */}
          <div className="mx-auto flex items-center justify-center h-16 w-16 rounded-full bg-primary/15 mb-6">
            <div className="relative">
              <Monitor className="h-8 w-8 text-primary" />
              <Smartphone className="h-4 w-4 text-red-500 absolute -top-1 -right-1" />
            </div>
          </div>
          
          {/* Title */}
          <h2 className="text-2xl font-bold text-gray-900 mb-4">
            Hanya untuk desktop
          </h2>
          
          {/* Message */}
          <div className="text-gray-600 mb-8 space-y-3">
            <p className="text-lg">
              Sistem kasir ini dirancang untuk komputer desktop dan tablet dengan layar yang lebih besar.
            </p>
            <p className="text-sm">
              Dukungan ponsel akan tersedia di pembaruan berikutnya. Gunakan perangkat dengan lebar layar 1024px atau lebih.
            </p>
          </div>
          
          {/* Current Screen Info */}
          <div className="bg-gray-50 rounded-lg p-4 mb-6">
            <p className="text-sm text-gray-600">
              Lebar layar saat ini: <span className="font-semibold text-gray-800">{window.innerWidth}px</span>
            </p>
            <p className="text-sm text-gray-600">
              Diperlukan: <span className="font-semibold text-gray-800">1024px atau lebih</span>
            </p>
          </div>
          
          {/* Alternative Option */}
          <div className="bg-primary/10 rounded-lg p-4 mb-6">
            <p className="text-sm text-primary mb-3">
              Gunakan layar pramusaji di ponsel untuk memesan dari meja.
            </p>
            <Button
              onClick={handleSwitchToVersion1}
              className="w-full bg-primary hover:bg-primary text-white font-medium py-2 px-4 rounded-lg transition-colors duration-200 text-sm"
            >
              <ExternalLink className="w-4 h-4 mr-2" />
              Buka layar pramusaji
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ScreenSizeDialog; 
