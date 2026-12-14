const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("wansDesktop", {
  chooseRepository: () => ipcRenderer.invoke("wans:choose-repository"),
  notifyIssue: (id, status, title) => ipcRenderer.send("wans:notify-issue", id, status, title),
});
