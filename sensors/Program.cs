using System.Security.Principal;
using System.Text.Json;
using LibreHardwareMonitor.Hardware;

string directory = args.Length > 0 ? args[0] : Path.Combine(AppContext.BaseDirectory, "data");
Directory.CreateDirectory(directory);
string target = Path.Combine(directory, "cpu-sensor.json");
using var mutex = new Mutex(true, "Local\\ESP32_PC_MONITOR_CPU_SENSOR", out bool ownsMutex);
if (!ownsMutex) return 0;
bool admin = new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
string stopFile = Path.Combine(directory, "stop-sensor.request");
void Save(float? value, string status) {
    string tmp = target + ".tmp";
    File.WriteAllText(tmp, JsonSerializer.Serialize(new { cpu_temp = value, status, ts = DateTimeOffset.UtcNow.ToUnixTimeSeconds() }));
    File.Move(tmp, target, true);
}
if (!admin) { Save(null, "Administrator rights required for CPU sensor"); return 2; }
File.Delete(stopFile);
var computer = new Computer { IsCpuEnabled = true };
try {
    computer.Open();
    while (true) {
        if (File.Exists(stopFile)) {
            File.Delete(stopFile);
            break;
        }
        try {
            var sensors = new List<ISensor>();
            void Read(IHardware h) {
                h.Update();
                sensors.AddRange(h.Sensors.Where(s => s.SensorType == SensorType.Temperature && s.Value.HasValue && float.IsFinite(s.Value.Value)));
                foreach (var sub in h.SubHardware) Read(sub);
            }
            foreach (var h in computer.Hardware) Read(h);
            int Priority(ISensor s) {
                string n = s.Name.ToLowerInvariant();
                if (n.Contains("tctl/tdie")) return 0;
                if (n.Contains("package")) return 1;
                if (n.Contains("tdie")) return 2;
                if (n.Contains("core") && n.Contains("average")) return 3;
                return 10;
            }
            var selected = sensors.Where(s => Priority(s) < 10 && s.Value >= 0 && s.Value <= 150).OrderBy(Priority).FirstOrDefault();
            Save(selected?.Value, selected is null ? "CPU package temperature unavailable" : selected.Name);
        } catch { Save(null, "Sensor read failed"); }
        Thread.Sleep(1000);
    }
} finally { computer.Close(); }
return 0;
