// ESP32-only telescope simulator: captive setup, persistent Wi-Fi modes and AUX replies.
// Physical UART1 transport is opt-in per boot over USB.
// All service state is handled in loop(); recovery must remain reachable after failed joins.
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <Preferences.h>
#include "aux_simulator.h"
#include "bench_accessories.h"
#include "portal_page.h"
#include "wired_aux.h"

const char *IDENTITY = "COSMOS-SIM-AMW007-0.3.6.2, ESP32 simulator";
const char *WIRED_IDENTITY = "COSMOS-AUX-AMW007-0.3.6.2, ESP32 wired relay";
WiredAux wired;
bool wiredTimeSite = false;
uint8_t wireFrame[258];
size_t wireUsed = 0;
const char *identity() { return wired.mode == WiredAux::Simulator ? IDENTITY : WIRED_IDENTITY; }
const char *AP_PASSWORD = "cosmossetup"; // Bench setup hotspot; no router credentials in source.
WebServer web(80);
DNSServer dns;
Preferences settings;
WiFiServer dataServer(2000), managementServer(3000);
WiFiClient control, manager;
WiFiUDP udp;
AuxSimulator mount;
BenchAccessories accessories;
String apName, savedSSID, savedPassword, serialLine, managementLine, formToken;
String savedMode = "station";
String stagedSSID, stagedPassword;
bool stagedSSIDSet = false, stagedPasswordSet = false;
String hotspotName, hotspotKey, stagedApName, stagedApKey;
struct StationNetwork {
  bool dhcp = true;
  IPAddress ip, gateway, mask;
} savedNet, stagedNet;
String stagedMode;
String recoveryReason;
bool recoveryBoot = false;
uint8_t frame[258];
size_t frameUsed = 0;
const char echoProbe[] = "hasEcho";
size_t echoProbeOffset = 0;
bool setupAP = false, wasConnected = false, listeners = false, storageOK = false;
bool hadControl = false;
bool scanRequested = false;
uint32_t connectStarted = 0, restartAt = 0, lastTick = 0, lastAdvert = 0;
uint32_t lastControl = 0, lastReconnect = 0, packets = 0, unknown = 0;

// Choose the current app-facing IP for status and management replies.
IPAddress activeAddress() {
  return WiFi.status() == WL_CONNECTED ? WiFi.localIP() : WiFi.softAPIP();
}

// Escape configuration text before inserting it into the setup page.
String html(const String &value) {
  String escaped = value;
  escaped.replace("&", "&amp;"); escaped.replace("<", "&lt;");
  escaped.replace(">", "&gt;"); escaped.replace("\"", "&quot;");
  escaped.replace("'", "&#39;"); return escaped;
}

// Report connection and virtual encoder state without printing router credentials.
void printStatus() {
  Serial.println(accessories.status());
  Serial.printf("STATUS simulator=1 wifi=%d ip=%s setup_ap=%d clients=%d packets=%lu unknown=%lu az=%lu alt=%lu\n",
    (int)WiFi.status(), WiFi.localIP().toString().c_str(), setupAP ? 1 : 0,
    control && control.connected() ? 1 : 0, (unsigned long)packets,
    (unsigned long)unknown, (unsigned long)AuxSimulator::count(mount.position[0]),
    (unsigned long)AuxSimulator::count(mount.position[1]));
  Serial.printf("NETWORK mode=%s ap_ip=%s ap_clients=%d\n", savedMode.c_str(),
    WiFi.softAPIP().toString().c_str(), (int)WiFi.softAPgetStationNum());
}

// Create an explicitly addressed hotspot/DHCP service before binding the portal.
void startSetup() {
  if (setupAP) return;
  WiFi.mode(WIFI_AP_STA);
  WiFi.setSleep(false);
  IPAddress address = savedMode == "hotspot" ? IPAddress(1, 2, 3, 4) : IPAddress(192, 168, 4, 1);
  bool configured = WiFi.softAPConfig(address, address, IPAddress(255, 255, 255, 0));
  const bool direct = savedMode == "hotspot" && !recoveryBoot;
  String network = direct && hotspotName.length() ? hotspotName : apName;
  String key = direct ? hotspotKey : String(AP_PASSWORD);
  if (!configured || !WiFi.softAP(network.c_str(), key.length() ? key.c_str() : nullptr, 1, false, 4)) {
    Serial.println("ERROR setup hotspot failed"); return;
  }
  setupAP = true;
  dns.start(53, "*", WiFi.softAPIP());
  web.begin(); // Rebind only after the AP interface and DHCP server exist.
  Serial.printf("SETUP ssid=%s url=http://%s/\n", network.c_str(), WiFi.softAPIP().toString().c_str());
}

// Serve mode selection, scan controls and any persistent connection-failure warning.
void portal() {
  String page = "<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<title>COSMOS telescope simulator</title><style>body{font:18px system-ui;max-width:650px;"
    "margin:30px auto;padding:20px;background:#16202b;color:white}input,button{font:inherit;"
    "padding:12px;box-sizing:border-box;width:100%;margin:8px 0}select{font:inherit;width:100%;padding:12px}"
    ".choice{display:block;margin:14px 0}.choice input{width:auto;margin-right:12px}"
    "[hidden]{display:none!important}.scanning{color:#ffcc66}small{color:#b9c9da}</style>"
    "<h1>COSMOS telescope controller</h1><p>Version 0.3.6.2. ";
  if (wired.mode == WiredAux::Simulator)
    page += "Virtual axes, GPS, RTC, focuser and two-channel dew controller. No physical motors are connected.</p>";
  else page += wired.mode == WiredAux::Programming ? "Wired programming relay.</p>" : "Wired AUX relay.</p>";
  if (recoveryReason.length()) {
    page += "<section role='alert' style='border:2px solid #ff9b87;padding:16px'>"
      "<h2>Wi-Fi connection failed</h2><p>" + html(recoveryReason) + "</p>"
      "<p>Your saved SSID is kept below for correction. Select a network and save to retry.</p></section>";
  }
  if (!storageOK) page += "<p role='alert'>Settings storage is unavailable. Configuration cannot be saved.</p>";
  page += "<p>Wi-Fi: " + String(WiFi.status() == WL_CONNECTED ? "connected" : "disconnected") +
    "<br>Infrastructure IP: <strong>" + WiFi.localIP().toString() + "</strong><br>SkySafari port: 2000</p>";
  page += "<p>Simulated azimuth: " + String(mount.position[0] * 360.0 / 16777216, 3) +
    "&deg;<br>Simulated altitude: " + String(mount.position[1] * 360.0 / 16777216, 3) + "&deg;</p>";
  if (setupAP && storageOK) {
    String form = FPSTR(CONFIG_FORM);
    form.replace("{{TOKEN}}", formToken);
    form.replace("{{SSID}}", html(savedSSID));
    form.replace("{{APNAME}}", html(hotspotName.length() ? hotspotName : apName));
    form.replace("{{HOTSPOT}}", savedMode == "hotspot" ? "checked" : "");
    form.replace("{{STATION}}", savedMode != "hotspot" ? "checked" : "");
    page += form;
  } else page += "<p>To change Wi-Fi, hold the board's BOOT button for 4 seconds, then release. "
    "This opens the setup hotspot and keeps existing settings until replaced.</p>";
  page += "<p><small>Local hotspot: SkySafari Celestron Wi-Fi / Direct Connect, 1.2.3.4:2000. "
    "Router network: Access Point mode using this ESP32's router-assigned IP. "
    "</small></p>";
  web.sendHeader("Cache-Control", "no-store");
  web.send(200, "text/html; charset=utf-8", page);
  Serial.println("HTTP portal served");
}

// Escape scanned SSIDs as JSON strings rather than executable page content.
String jsonText(const String &value) {
  String result = "\"";
  const char *digits = "0123456789abcdef";
  for (size_t i = 0; i < value.length(); ++i) {
    uint8_t c = value[i];
    if (c == '"' || c == '\\') { result += '\\'; result += (char)c; }
    else if (c < 32) { result += "\\u00"; result += digits[c >> 4]; result += digits[c & 15]; }
    else result += (char)c;
  }
  return result + "\"";
}

// Start or collect a bounded asynchronous scan; expose supported security metadata.
void scanNetworks() {
  if (!setupAP) { web.send(403, "text/plain", "Open the setup hotspot to scan."); return; }
  web.sendHeader("Cache-Control", "no-store");
  if (web.hasArg("start") && !scanRequested) {
    WiFi.scanDelete();
    scanRequested = true;
    int state = WiFi.scanNetworks(true, true);
    if (state < -1) {
      scanRequested = false;
      web.send(503, "text/plain", "Could not start Wi-Fi scan."); return;
    }
    Serial.println("SCAN started");
  }
  int count = WiFi.scanComplete();
  if (!scanRequested || count == -1) {
    web.send(202, "application/json", "{\"scanning\":true}"); return;
  }
  if (count < 0) {
    scanRequested = false;
    web.send(503, "text/plain", "Wi-Fi scan failed. Try again."); return;
  }
  String result = "{\"networks\":[";
  int limit = count < 32 ? count : 32;
  for (int i = 0; i < limit; ++i) {
    int auth = (int)WiFi.encryptionType(i);
    const char *security = "Unsupported security";
    bool supported = false;
    if (auth == 0) { security = "Open"; supported = true; }
    else if (auth == 1) security = "WEP (unsupported)";
    else if (auth == 2) { security = "WPA Personal"; supported = true; }
    else if (auth == 3) { security = "WPA2 Personal"; supported = true; }
    else if (auth == 4) { security = "WPA/WPA2 Personal"; supported = true; }
    else if (auth == 5) security = "Enterprise (unsupported)";
    else if (auth == 6) security = "WPA3 (unsupported in this build)";
    else if (auth == 7) { security = "WPA2/WPA3 Personal (WPA2 compatible)"; supported = true; }
    if (i) result += ',';
    result += "{\"ssid\":" + jsonText(WiFi.SSID(i)) + ",\"rssi\":" + String(WiFi.RSSI(i)) +
      ",\"security\":" + jsonText(security) + ",\"supported\":" + (supported ? "true" : "false") +
      ",\"open\":" + (auth == 0 ? "true" : "false") + "}";
  }
  result += "]}";
  WiFi.scanDelete(); scanRequested = false;
  web.send(200, "application/json", result);
  Serial.printf("SCAN completed count=%d\n", count);
}

// Shared portal/management persistence. NEEDS ON-DEVICE TESTING (v0.2.3).
// No credential values are printed. One blob is the source of truth for both UIs.
bool persistWifi(const String &mode, const String &ssid, const String &password,
                 const StationNetwork &net, const String &directName, const String &directKey) {
  if (!storageOK) return false;
  String blob = String("4\n") + directName + "\n" + directKey + "\n3\n" + (net.dhcp ? "1" : "0") + "\n" + net.ip.toString() +
    "\n" + net.gateway.toString() + "\n" + net.mask.toString() + "\n2\n" +
    mode + "\n" + ssid.length() + "\n" + ssid + password;
  if (settings.putString("config", blob) != blob.length()) return false;
  return !settings.isKey("recovery") || settings.remove("recovery");
}

bool validStation(const String &ssid, const String &password) {
  if (!ssid.length() || ssid.length() > 32) return false;
  for (size_t i=0; i<ssid.length(); ++i) if ((uint8_t)ssid[i] < 32) return false;
  if (!password.length()) return true;
  if (password.length() == 64) {
    for (size_t i=0; i<password.length(); ++i) if (!isxdigit((unsigned char)password[i])) return false;
    return true;
  }
  if (password.length() < 8 || password.length() > 63) return false;
  for (size_t i=0; i<password.length(); ++i)
    if ((uint8_t)password[i] < 32 || (uint8_t)password[i] > 126) return false;
  return true;
}

// Validate one configuration record, persist it and schedule reboot after responding.
void configure() {
  if (!setupAP || !storageOK || web.arg("token") != formToken) {
    web.send(403, "text/plain", "Setup is unavailable or this form has expired."); return;
  }
  String mode = web.arg("mode");
  if (mode != "hotspot" && mode != "station") {
    web.send(400, "text/plain", "Select a connection mode."); return;
  }
  String ssid = web.arg("ssid"), password = web.arg("password");
  if (mode == "hotspot") { ssid = ""; password = ""; }
  if (mode == "station" && !validStation(ssid, password)) {
    web.send(400, "text/plain", "Check SSID and password length/security."); return;
  }
  if (!persistWifi(mode, ssid, password, StationNetwork(), hotspotName, hotspotKey)) {
    web.send(500, "text/plain", "Save failed or recovery state could not be cleared; verify before retrying."); return;
  }
  String next = mode == "hotspot" ? "Join " + html(hotspotName.length() ? hotspotName : apName) +
    ". Open http://1.2.3.4/; use Direct Connect in SkySafari." :
    "Reconnect your phone to that router Wi-Fi. The simulator will join automatically. "
    "Its IP is printed on USB serial and shown by your router. If it cannot connect within 30 seconds, "
    "it reboots once into setup. Rejoin " + apName + " and open http://192.168.4.1/ to see the error and retry.";
  web.send(200, "text/html; charset=utf-8", "<meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<h1>Saved. Rebooting.</h1><p>" + next + "</p>");
  Serial.println("CONFIG_SAVED reboot pending; credentials not printed");
  restartAt = millis() + 1000;
}

// Release the single app client and stop all in-memory motion.
void closeControl() {
  accessories.clearTransaction();
  control.stop(); hadControl = false; frameUsed = 0; mount.stop();
  Serial.println("CLIENT_DISCONNECTED simulated movement stopped");
}

// A physical handset may poll the local GNSS/RTC with no Wi-Fi client present.
// USB opts into these two addresses only on a bus without another time/site device.
void observeWiredByte(uint8_t value) {
  if (!wireUsed && value != 0x3b) return;
  wireFrame[wireUsed++] = value;
  if (wireUsed == 2 && wireFrame[1] < 3) { wireUsed = 0; return; }
  if (wireUsed < 2 || wireUsed != wireFrame[1] + 3u) return;
  uint8_t sum = 0;
  for (size_t i = 1; i < wireUsed; ++i) sum += wireFrame[i];
  if (!sum && (wireFrame[3] == 0xb0 || wireFrame[3] == 0xb2)) {
    uint8_t response[32];
    size_t length = accessories.reply(wireFrame, wireUsed, response);
    if (length && !wired.write(response, length)) ++unknown;
  }
  wireUsed = 0;
}

// Persist a failure marker and reboot once into setup; avoid an endless join loop.
void recoverConnection() {
  recoveryReason = "The previous Wi-Fi configuration could not connect within 30 seconds. Please try again.";
  recoveryBoot = true;
  closeControl();
  // The durable marker makes the next boot stay in setup rather than retry/reboot forever.
  if (storageOK && settings.putString("recovery", recoveryReason) == recoveryReason.length()) {
    Serial.println("WIFI_TIMEOUT recovery saved; rebooting once into captive portal");
    restartAt = millis() + 250;
  } else {
    Serial.println("ERROR recovery marker write failed; opening portal without reboot");
    startSetup(); // Remain reachable even if flash storage is faulty.
  }
}

// Reassemble bounded AUX frames, validate checksums, echo and answer virtual commands.
void receiveByte(uint8_t byte) {
  // CFM asks once at connection start whether request frames will be echoed.
  // Accept fragmented input and leave the first binary frame intact.
  if (echoProbeOffset < sizeof(echoProbe) - 1) {
    if (echoProbeOffset == 0 && (byte == '\r' || byte == '\n')) return;
    if (byte == echoProbe[echoProbeOffset]) {
      if (++echoProbeOffset == sizeof(echoProbe) - 1) control.print(echoProbe);
      return;
    }
    echoProbeOffset = sizeof(echoProbe) - 1;
  }
  if (!frameUsed && byte != 0x3b) return;
  frame[frameUsed++] = byte;
  if (frameUsed == 2 && frame[1] < 3) { frameUsed = 0; return; }
  if (frameUsed >= 2 && frameUsed == frame[1] + 3u) {
    uint8_t sum = 0;
    for (size_t i = 1; i < frameUsed; ++i) sum += frame[i];
    if (sum == 0) {
      ++packets;
      if (wired.mode == WiredAux::Mount) {
        if (!wired.write(frame, frameUsed)) closeControl();
        frameUsed = 0;
        return;
      }
      control.write(frame, frameUsed); // Match the AUX bus echo seen on the real adapter.
      uint8_t response[32];
      size_t length = mount.reply(frame, frameUsed, response);
      if (!length) length = accessories.reply(frame, frameUsed, response);
      if (length) control.write(response, length);
      else {
        ++unknown;
        Serial.printf("UNSUPPORTED destination=%02x command=%02x length=%u\n",
          frame[3], frame[4], (unsigned int)(frameUsed - 6));
      }
    } else Serial.println("BAD_CHECKSUM");
    frameUsed = 0;
  }
}

// Experimental AMW007-style configuration. NEEDS REAL APP/HARDWARE TESTING.
// Staging belongs to this connection, is discarded on disconnect, and only save
// persists. No AUX commands are generated. Never return passkeys via get all.
String managementCommand(const String &line) {
  if (line == "version") return identity();
  if (line == "get wlan.mac" || line == "get wl m") return WiFi.macAddress();
  if (line == "get softap.mac") return WiFi.softAPmacAddress();
  if (line == "get wlan.rssi") return String(WiFi.RSSI());
  if (line == "get wlan.network.status") return WiFi.status() == WL_CONNECTED ? "1" : "0";
  if (line == "get wlan.info") return WiFi.status() == WL_CONNECTED ? WiFi.SSID() : "Disconnected";
  if (line == "get wlan.passkey" || line == "get softap.passkey") return "********";
  if (line == "get wlan.static.gateway") return stagedNet.gateway.toString();
  if (line == "get wlan.static.netmask") return stagedNet.mask.toString();
  if (line == "get wlan.static.ip") return stagedNet.ip.toString();
  if (line == "get wlan.dhcp.enabled") return stagedNet.dhcp ? "1" : "0";
  if (line == "get wlan.ip") return activeAddress().toString();
  if (line == "get uart.baud" || line == "get bus.uart.baud" || line == "get bu u b") return String(wired.baud);
  if (line.startsWith("set uart.baud ") || line.startsWith("set bus.uart.baud ") || line.startsWith("set bu u b ")) {
    String speed = line.substring(line.lastIndexOf(' ') + 1);
    if (speed != "19200" && speed != "115200") return "ERR unsupported UART speed";
    if (wired.mode != WiredAux::Programming) return "ERR select AUX PROGRAM over USB";
    wired.setBaud(speed.toInt());
    return "Set OK";
  }
  if (line.startsWith("snapshot ")) return accessories.snapshotCommand(line, mount);
  if (line == "sim status") return accessories.status();
  if (line.startsWith("sim site ")) return accessories.setSite(line.substring(9));
  if (line == "get cosmos.wifi.config") return "1";
  if (line == "get wlan.ssid") return stagedSSIDSet ? stagedSSID : savedSSID;
  if (line == "help" || line == "help commands") return "get, set, save, reboot, load defaults, factory_reset, exit";
  if (line.startsWith("set ") || line == "save" || line == "reboot" || line == "load defaults" ||
      line.startsWith("factory_reset ")) {
    if (control && control.connected()) return "ERR disconnect telescope control first";
    if (restartAt) return "ERR restart pending";
    if (line == "reboot") { restartAt = millis() + 600; return "Success"; }
    if (line == "load defaults" || line.startsWith("factory_reset ")) {
      if (line != "load defaults" && !line.substring(14).equalsIgnoreCase(WiFi.macAddress()))
        return "ERR MAC mismatch";
      stagedSSID = ""; stagedPassword = ""; stagedSSIDSet = stagedPasswordSet = true;
      stagedMode = "hotspot"; stagedApName = apName; stagedApKey = AP_PASSWORD;
      stagedNet = StationNetwork();
      if (line == "load defaults") return "Success";
      if (!persistWifi(stagedMode, "", "", stagedNet, stagedApName, stagedApKey)) return "ERR save failed";
      restartAt = millis() + 1000; return "Success";
    }
    if (line.startsWith("set softap.ssid ") || line.startsWith("set softap.passkey ")) {
      bool name = line.startsWith("set softap.ssid ");
      String value = line.substring(name ? 16 : 19);
      if (value.length() < 2 || !value.startsWith("\"") || !value.endsWith("\""))
        return "ERR expected quoted value";
      value = value.substring(1, value.length()-1);
      if (!validStation(name ? value : String("AP"), name ? String("") : value) ||
          (!name && value.length() > 63)) return "ERR invalid hotspot setting";
      if (name) stagedApName = value;
      else if (value != "********") stagedApKey = value; // CPWI echoes the masked getter.
      return "Set OK";
    }
    if (line == "set wlan.dhcp.enabled 1" || line == "set wlan.dhcp.enabled 0") {
      stagedNet.dhcp = line.endsWith("1"); return "Set OK";
    }
    if (line.startsWith("set wlan.static.")) {
      int space = line.lastIndexOf(' ');
      IPAddress addr;
      if (!addr.fromString(line.substring(space+1))) return "ERR invalid IPv4";
      String field = line.substring(4, space);
      if (field == "wlan.static.ip") stagedNet.ip = addr;
      else if (field == "wlan.static.gateway") stagedNet.gateway = addr;
      else if (field == "wlan.static.netmask") stagedNet.mask = addr;
      else return "ERR unsupported parameter";
      return "Set OK";
    }
    if (line == "set wifi.mode 1" || line == "set wifi.mode 2") {
      stagedMode = line.endsWith("1") ? "station" : "hotspot"; return "Set OK";
    }
    bool ssid = line.startsWith("set wlan.ssid ");
    bool pass = line.startsWith("set wlan.passkey ");
    if (ssid || pass) {
      String value = line.substring(ssid ? 14 : 17);
      if (!value.startsWith("\"") || !value.endsWith("\"")) return "ERR expected quoted value";
      value = value.substring(1, value.length()-1);
      if (value.indexOf('"') >= 0 || value.indexOf('\\') >= 0) return "ERR unsupported quoting";
      if (ssid) { stagedSSID = value; stagedSSIDSet = true; }
      else if (value != "********") { stagedPassword = value; stagedPasswordSet = true; }
      return "Set OK";
    }
    if (line == "save") {
      String ssid = stagedSSIDSet ? stagedSSID : savedSSID;
      String password = stagedPasswordSet ? stagedPassword : savedPassword;
      String mode = stagedMode.length() ? stagedMode : (stagedSSIDSet ? "station" : savedMode);
      if (mode == "station" && !validStation(ssid, password)) return "ERR invalid Wi-Fi settings";
      if (!stagedNet.dhcp && (!uint32_t(stagedNet.ip) || !uint32_t(stagedNet.mask) ||
          !uint32_t(stagedNet.gateway))) return "ERR incomplete static IPv4 settings";
      if (!persistWifi(mode, ssid, password, stagedNet, stagedApName, stagedApKey)) return "ERR save failed";
      restartAt = millis() + 1000;
      return "Success";
    }
  }
  return "ERR unsupported command";
}

// Service management with bounded work so motion transport remains responsive.
void serviceManagement() {
  WiFiClient incoming = managementServer.available();
  if (incoming) {
    if (manager && manager.connected()) incoming.stop();
    else { manager = incoming; managementLine = ""; stagedSSID = ""; stagedPassword = ""; stagedSSIDSet = stagedPasswordSet = false; stagedMode = ""; stagedNet = savedNet; stagedApName = hotspotName; stagedApKey = hotspotKey; }
  }
  int budget = 256;
  while (manager && manager.available() && budget-- > 0) {
    char c = manager.read();
    if (c == '\n') {
      managementLine.trim();
      String reply = managementCommand(managementLine);
      if (managementLine == "get wifi.mode") reply = (stagedMode.length() ? stagedMode : savedMode) == "hotspot" ? "2" : "1";
      else if (managementLine == "get softap.ssid") reply = stagedApName.length() ? stagedApName : apName;
      else if (managementLine == "get all") reply = "wifi.mode: " + String(savedMode == "hotspot" ? "2" : "1") +
        "\r\nwlan.dhcp.enabled: " + (stagedNet.dhcp ? "1" : "0") + "\r\nwlan.static.ip: " + stagedNet.ip.toString() +
        "\r\nwlan.static.gateway: " + stagedNet.gateway.toString() + "\r\nwlan.static.netmask: " + stagedNet.mask.toString() +
        "\r\nwlan.mac: " + WiFi.macAddress() + "\r\nwlan.ssid: " + (stagedSSIDSet ? stagedSSID : savedSSID) +
        "\r\nsoftap.ssid: " + apName + "\r\nuart.baud: " + String(wired.baud);
      else if (managementLine == "exit") { manager.stop(); managementLine = ""; break; }
      manager.print(reply + "\r\n> "); managementLine = "";
    } else if (managementLine.length() < 255) managementLine += c;
    else { manager.stop(); managementLine = ""; break; }
  }
  // CPWI keeps this connection open while the operator edits the dialog.
  // The peer closes it or sends exit when finished.
}

// Initialize network/storage services and choose saved connection or recovery setup.
void setup() {
  Serial.begin(115200);
  accessories.begin();
  pinMode(0, INPUT_PULLUP);
  WiFi.persistent(false); WiFi.setAutoReconnect(false);
  WiFi.mode(WIFI_STA); WiFi.disconnect(false); WiFi.setSleep(false);
  // Set security threshold after reading the saved credentials below.
  String mac = WiFi.macAddress(); mac.replace(":", "");
  apName = "Celestron-" + mac.substring(6);
  hotspotKey = AP_PASSWORD;
  WiFi.setHostname(apName.c_str());
  formToken = String(esp_random(), HEX) + String(esp_random(), HEX);
  storageOK = settings.begin("cosmos-sim", false);
  if (storageOK) {
    recoveryReason = settings.getString("recovery", "");
    recoveryBoot = recoveryReason.length() > 0;
    String blob = settings.getString("config", "");
    if (blob.startsWith("4\n")) {
      blob.remove(0, 2);
      int endName = blob.indexOf('\n'), endKey = blob.indexOf('\n', endName+1);
      if (endName >= 0 && endKey > endName) {
        hotspotName = blob.substring(0, endName); hotspotKey = blob.substring(endName+1, endKey);
        blob.remove(0, endKey+1);
      }
    }
    if (blob.startsWith("3\n")) {
      blob.remove(0, 2);
      savedNet.dhcp = !blob.startsWith("0\n");
      blob.remove(0, 2);
      for (IPAddress *addr : {&savedNet.ip, &savedNet.gateway, &savedNet.mask}) {
        int end = blob.indexOf('\n');
        if (end < 0 || !addr->fromString(blob.substring(0, end))) { blob = ""; break; }
        blob.remove(0, end+1);
      }
    }
    if (blob.startsWith("2\n")) {
      int modeEnd = blob.indexOf('\n', 2);
      if (modeEnd > 2) {
        String mode = blob.substring(2, modeEnd);
        if (mode == "hotspot" || mode == "station") {
          savedMode = mode;
          blob = "1\n" + blob.substring(modeEnd + 1);
        }
      }
    }
    int separator = blob.indexOf('\n', 2);
    if (blob.startsWith("1\n") && separator > 2) {
      int length = blob.substring(2, separator).toInt();
      if (length > 0 && length <= 32 && blob.length() >= (size_t)(separator + 1 + length)) {
        savedSSID = blob.substring(separator + 1, separator + 1 + length);
        savedPassword = blob.substring(separator + 1 + length);
      }
    }
  }
  // A saved password must not silently fall back to an open same-name AP.
  WiFi.setMinSecurity(savedPassword.length() ? WIFI_AUTH_WPA_PSK : WIFI_AUTH_OPEN);
  web.on("/", HTTP_GET, portal);
  web.on("/configure", HTTP_POST, configure);
  web.on("/scan", HTTP_GET, scanNetworks);
  web.onNotFound(portal);
  Serial.println("BOOT COSMOS ESP32 v0.3.6.2 -- simulator, physical AUX disabled");
  if (recoveryBoot) Serial.println("RECOVERY_BOOT staying in setup until configuration is corrected");
  if (!recoveryBoot && savedMode != "hotspot" && savedSSID.length()) {
    if (!savedNet.dhcp) WiFi.config(savedNet.ip, savedNet.gateway, savedNet.mask, savedNet.gateway);
    WiFi.begin(savedSSID.c_str(), savedPassword.c_str());
    connectStarted = millis(); lastReconnect = millis();
    Serial.println("JOIN_SAVED_NETWORK");
  } else startSetup();
  lastTick = millis(); printStatus();
}

// Service networking, recovery deadlines and simulated motion without an AUX interface.
void loop() {
  uint32_t now = millis();
  accessories.service(now, mount.settings);
  mount.tick((now - lastTick) / 1000.0); lastTick = now;
  web.handleClient();
  if (setupAP) dns.processNextRequest();
  if (restartAt && (int32_t)(now - restartAt) >= 0) ESP.restart();
  bool connected = WiFi.status() == WL_CONNECTED;
  if (connected && !wasConnected) {
    Serial.printf("WIFI_CONNECTED simulator_ip=%s port=2000\n", WiFi.localIP().toString().c_str());
    if (setupAP) { dns.stop(); WiFi.softAPdisconnect(true); WiFi.mode(WIFI_STA); setupAP = false; }
    // Mode/interface changes can invalidate sockets on older networking cores.
    dataServer.end(); managementServer.end(); udp.stop(); listeners = false;
    web.begin();
  } else if (!connected && wasConnected) {
    closeControl(); manager.stop(); udp.stop();
    dataServer.end(); managementServer.end(); listeners = false;
    connectStarted = now;
    Serial.println("WIFI_LOST; settings retained");
  }
  wasConnected = connected;
  if (!connected && !recoveryBoot && !restartAt && savedMode != "hotspot" &&
      savedSSID.length() && now - connectStarted > 30000) recoverConnection();
  if (!connected && !recoveryBoot && savedMode != "hotspot" && savedSSID.length() && now - lastReconnect > 10000) {
    lastReconnect = now; WiFi.reconnect();
  }
  static uint32_t buttonAt = 0;
  static bool buttonHandled = false;
  if (!digitalRead(0)) {
    if (!buttonAt) buttonAt = now;
    if (!buttonHandled && now - buttonAt > 4000) { startSetup(); buttonHandled = true; }
  } else { buttonAt = 0; buttonHandled = false; }
  int budget = 128;
  while (Serial.available() && budget-- > 0) {
    char c = Serial.read();
    if (c == '\n') {
      serialLine.trim();
      if (serialLine == "STATUS") printStatus();
      else if (serialLine == "AUX SIM" || serialLine == "AUX LIVE" || serialLine == "AUX LIVE GPS RTC" || serialLine == "AUX PROGRAM") {
        closeControl();
        wireUsed = 0;
        wiredTimeSite = serialLine == "AUX LIVE GPS RTC";
        wired.select(serialLine.startsWith("AUX LIVE") ? WiredAux::Mount :
                     serialLine == "AUX PROGRAM" ? WiredAux::Programming : WiredAux::Simulator);
        Serial.println(serialLine);
      }
      else if (serialLine.startsWith("snapshot ")) Serial.println(accessories.snapshotCommand(serialLine, mount));
      else if (serialLine == "SETUP") startSetup();
      else if (serialLine == "RESET_WIFI") {
        if (storageOK && settings.clear()) { Serial.println("WIFI_SETTINGS_CLEARED"); restartAt = now + 200; }
      }
      else if (serialLine == "REBOOT") restartAt = now + 200;
      serialLine = "";
    } else if (serialLine.length() < 80) serialLine += c;
  }
  bool reachable = connected || setupAP;
  if (reachable && !listeners) {
    dataServer.begin(); managementServer.begin(); udp.begin(55555);
    listeners = true; lastAdvert = now - 1000;
    Serial.printf("SIMULATOR_LISTENING ip=%s tcp=2000,3000\n", activeAddress().toString().c_str());
  }
  if (reachable && listeners) {
    if (now - lastAdvert >= 1000) {
      lastAdvert = now;
      IPAddress address = activeAddress();
      IPAddress mask = connected ? WiFi.subnetMask() : IPAddress(255, 255, 255, 0), broadcast;
      for (int i = 0; i < 4; ++i) broadcast[i] = address[i] | ~mask[i];
      String advert = "{\"mac\":\"" + (connected ? WiFi.macAddress() : WiFi.softAPmacAddress()) + "\",\"version\":\"" + identity() + "\"}";
      udp.beginPacket(broadcast, 55555); udp.write((const uint8_t *)advert.c_str(), advert.length()); udp.endPacket();
    }
    WiFiClient incoming = dataServer.available();
    if (incoming) {
      if (control && control.connected()) incoming.stop();
      else {
        mount.stop(); frameUsed = 0; echoProbeOffset = 0; control = incoming; hadControl = true; control.setNoDelay(true);
        lastControl = now; Serial.println("CLIENT_CONNECTED simulated AUX only");
      }
    }
    budget = 256;
    if (wired.mode == WiredAux::Programming && control && control.available()) {
      uint8_t block[256];
      size_t count = 0;
      // Detect the optional CFM greeting once. A nonmatching prefix is payload.
      while (echoProbeOffset < sizeof(echoProbe)-1 && control.available()) {
        uint8_t value = control.read();
        if (value != echoProbe[echoProbeOffset]) {
          memcpy(block, echoProbe, echoProbeOffset); count = echoProbeOffset;
          block[count++] = value; echoProbeOffset = sizeof(echoProbe)-1;
        } else if (++echoProbeOffset == sizeof(echoProbe)-1) control.print(echoProbe);
      }
      int available = control.available();
      if (available > 0) {
        int received = control.read(block + count, min((int)(sizeof(block)-count), available));
        if (received > 0) count += received;
      }
      if (count && !wired.write(block, count)) closeControl();
      lastControl = now;
    }
    while (wired.mode != WiredAux::Programming && control && control.available() && budget-- > 0) {
      lastControl = now; receiveByte(control.read());
    }
    if (wired.mode != WiredAux::Simulator && Serial1.available()) {
      uint8_t block[256];
      size_t count = 0;
      while (count < sizeof(block) && Serial1.available()) block[count++] = Serial1.read();
      if (control && control.connected() && control.write(block, count) != count) closeControl();
      if (wiredTimeSite) for (size_t i = 0; i < count; ++i) observeWiredByte(block[i]);
    }
    if (hadControl && (!control.connected() ||
        (wired.mode == WiredAux::Simulator && now - lastControl > 15000))) closeControl();
    serviceManagement();
  }
  delay(2);
}
