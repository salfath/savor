package id.web.gcg.savor;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.os.Build;
import android.util.Base64;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.OutputStream;
import java.util.Set;
import java.util.UUID;

@CapacitorPlugin(
    name = "SavorBluetoothPrinter",
    permissions = {
        @Permission(alias = "bluetooth", strings = { Manifest.permission.BLUETOOTH, Manifest.permission.BLUETOOTH_ADMIN }),
        @Permission(alias = "connect", strings = { Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN })
    }
)
public class SavorBluetoothPrinterPlugin extends Plugin {
    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB");

    private BluetoothSocket socket;
    private OutputStream output;

    @PluginMethod
    public void list(PluginCall call) {
        if (!ensurePermission(call, "listAfterPermission")) {
            return;
        }
        listAfterPermission(call);
    }

    @PermissionCallback
    public void listAfterPermission(PluginCall call) {
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null) {
            call.reject("Bluetooth tidak tersedia di perangkat ini.");
            return;
        }
        if (!adapter.isEnabled()) {
            call.reject("Bluetooth belum dinyalakan.");
            return;
        }

        JSArray devices = new JSArray();
        Set<BluetoothDevice> bonded = adapter.getBondedDevices();
        if (bonded != null) {
            for (BluetoothDevice device : bonded) {
                JSObject row = new JSObject();
                row.put("name", device.getName());
                row.put("address", device.getAddress());
                devices.put(row);
            }
        }

        JSObject result = new JSObject();
        result.put("devices", devices);
        call.resolve(result);
    }

    @PluginMethod
    public void connect(PluginCall call) {
        if (!ensurePermission(call, "connectAfterPermission")) {
            return;
        }
        connectAfterPermission(call);
    }

    @PermissionCallback
    public void connectAfterPermission(PluginCall call) {
        String address = call.getString("address");
        if (address == null || address.isEmpty()) {
            call.reject("Alamat printer kosong.");
            return;
        }

        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            call.reject("Bluetooth belum siap.");
            return;
        }

        try {
            closeQuietly();
            BluetoothDevice device = adapter.getRemoteDevice(address);
            adapter.cancelDiscovery();
            socket = device.createRfcommSocketToServiceRecord(SPP_UUID);
            socket.connect();
            output = socket.getOutputStream();
            call.resolve();
        } catch (Exception error) {
            closeQuietly();
            call.reject("Printer gagal dihubungkan: " + error.getMessage());
        }
    }

    @PluginMethod
    public void write(PluginCall call) {
        String data = call.getString("data");
        if (data == null || data.isEmpty()) {
            call.reject("Data cetak kosong.");
            return;
        }
        if (output == null) {
            call.reject("Printer belum terhubung.");
            return;
        }

        try {
            output.write(Base64.decode(data, Base64.DEFAULT));
            output.flush();
            call.resolve();
        } catch (Exception error) {
            call.reject("Printer gagal menerima data: " + error.getMessage());
        }
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        closeQuietly();
        call.resolve();
    }

    private boolean ensurePermission(PluginCall call, String callback) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (getPermissionState("connect") != PermissionState.GRANTED) {
                requestPermissionForAlias("connect", call, callback);
                return false;
            }
            return true;
        }
        if (getPermissionState("bluetooth") != PermissionState.GRANTED) {
            requestPermissionForAlias("bluetooth", call, callback);
            return false;
        }
        return true;
    }

    private void closeQuietly() {
        try {
            if (output != null) {
                output.close();
            }
        } catch (Exception ignored) {
        }
        try {
            if (socket != null) {
                socket.close();
            }
        } catch (Exception ignored) {
        }
        output = null;
        socket = null;
    }
}
