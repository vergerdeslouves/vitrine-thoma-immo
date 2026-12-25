// Service worker minimal : rend la page d'admin installable, sans cache (toujours la version en ligne).
self.addEventListener("install", function(){ self.skipWaiting(); });
self.addEventListener("activate", function(e){ e.waitUntil(self.clients.claim()); });
self.addEventListener("fetch", function(){ });
