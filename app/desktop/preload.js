const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("flame", {
  send: (command) => ipcRenderer.send("engine-command", command),
  on: (callback) => ipcRenderer.on("engine-event", (_event, message) => callback(message)),
  pickExportPath: () => ipcRenderer.invoke("pick-export-path"),
  openPrivacySettings: (which) => ipcRenderer.send("open-privacy-settings", which),
  platform: process.platform,
  demo: process.argv.includes("--demo"),
});
