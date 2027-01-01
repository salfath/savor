package id.web.gcg.savor;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(SavorBluetoothPrinterPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
