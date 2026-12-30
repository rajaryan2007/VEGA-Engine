-- Breakout: link three relays in any order and return to the gate.
-- Survival: clear successive waves, with a short break to resupply.
--
-- Everything the HUD shows passes through here, except the ammunition, which
-- Weapon.lua keeps. The mouse belongs to the game only while the cursor is
-- locked: Escape (or the window losing focus) releases it, which pauses. The
-- card shown then has the resume button and the mouse sensitivity slider.

local BREAK = 6.0 -- seconds between waves
-- The slider's ends, in Counter-Strike sensitivity units (Player.lua).
local SENSITIVITY_MIN, SENSITIVITY_MAX, SENSITIVITY_DEFAULT = 0.2, 5.0, 1.6
local SPAWN_GAP = 1.6
local MAX_IN_AIR = 6
local LINK_SECONDS, RADIUS = 5, 2.8
local SPAWNS = {
    { -26, 9, -20 }, { 0, 11, -21 }, { 26, 10, -20 }, { 28, 9, -2 }, { -28, 9, 0 }, { 22, 10, 20 }, { -22, 9, 20 },
}

local function approach(current, target, rate, dt)
    return current + (target - current) * math.min(1.0, rate * dt)
end

local function waveSize(wave) return math.min(3 + (wave - 1) * 2, 16) end

local function showPanels(self, visible)
    for _, panel in ipairs(self.panels) do panel:SetVisible(visible) end
end

function OnCreate(self)
    self.player = Find("Player")
    self.weapon = Find("Weapon Rig")
    self.template = Find("Template Drone")
    self.camera = Find("Camera")
    self.run = 0
    self.relays = {}
    for _, name in ipairs({ "Mid", "West", "East" }) do
        local marker = Find(name)
        self.relays[#self.relays + 1] = { name = name, marker = marker, pos = marker:GetPosition() }
    end
    local gate = Find("South Gate")
    self.exit = { name = "South Gate", marker = gate, pos = gate:GetPosition() }
    self.hud = {
        card = Find("HUD Card"), title = Find("HUD Title"), tagline = Find("HUD Tagline"),
        play = Find("HUD Play"), survival = Find("HUD Survival"), controls = Find("HUD Controls"),
        task = Find("HUD Task"), route = Find("HUD Route"), transfer = Find("HUD Transfer"),
        sensitivity = Find("HUD Sensitivity"), sensitivityValue = Find("HUD Sensitivity Value"),
        wave = Find("HUD Wave"), drones = Find("HUD Drones"), score = Find("HUD Score"),
        health = Find("HUD Health Value"), bar = Find("HUD Health Bar"), hurt = Find("HUD Hurt"),
        hit = Find("HUD Hit"), points = Find("HUD Points"),
        message = Find("HUD Message"), submessage = Find("HUD Submessage"),
    }
    self.panels = { Find("HUD Top"), Find("HUD Health"), Find("HUD Ammo Panel") }
    showPanels(self, false)
    self.state = "title"
    self.wave = 0
    self.score = 0
    self.kills = 0
    self.drones = {}
    self.toSpawn = 0
    self.alive = 0
    self.spawnTimer = 0.0
    self.breakTimer = 0.0
    self.hurt = 0.0
    self.hitTimer = 0.0
    self.pointsTimer = 0.0
    self.messageTimer = 0.0
    self.heartbeat = 0.0
    self.health = 100
    self.playClicks = self.hud.play:GetClicks()
    self.survivalClicks = self.hud.survival:GetClicks()
    self.hud.sensitivity:SetValue((SENSITIVITY_DEFAULT - SENSITIVITY_MIN) / (SENSITIVITY_MAX - SENSITIVITY_MIN))
end

function RunNumber(self)
    return self.run
end

function IsPaused(self)
    return self.state ~= "playing"
end

local function message(self, text, sub, seconds)
    self.hud.message:SetText(text)
    self.hud.submessage:SetText(sub or "")
    self.hud.message:SetVisible(true)
    self.hud.submessage:SetVisible(true)
    self.messageTimer = seconds
end

local function showCard(self, title, tagline)
    local paused = self.state == "paused"
    showPanels(self, false)
    self.hud.task:SetVisible(false)
    self.hud.message:SetVisible(false)
    self.hud.submessage:SetVisible(false)
    self.hud.card:SetVisible(true)
    self.hud.title:SetText(title)
    self.hud.tagline:SetText(tagline)
    self.hud.play:SetText(paused and "RESUME" or "BREAKOUT")
    self.hud.survival:SetText(paused and "MAIN MENU" or "SURVIVAL")
    self.hud.controls:SetVisible(paused or self.state == "title")
end

-- The slider on the card, read while it is up; the player turns by it at once.
local function readSensitivity(self)
    local value = SENSITIVITY_MIN + self.hud.sensitivity:GetValue() * (SENSITIVITY_MAX - SENSITIVITY_MIN)
    self.hud.sensitivityValue:SetText(string.format("%.2f", value))
    self.player:Call("SetSensitivity", value)
end

local function showStatus(self)
    self.hud.wave:SetText(self.mission and ("LINKS " .. self.links .. "/" .. #self.relays) or ("WAVE " .. self.wave))
    self.hud.drones:SetText("DRONES " .. (self.toSpawn + self.alive))
    self.hud.score:SetText(tostring(self.score))
end

local function setPlaying(self, playing)
    self.player:Call("SetActive", playing)
    self.weapon:Call("SetArmed", playing)
end

local function startWave(self)
    self.wave = self.wave + 1
    self.toSpawn = waveSize(self.wave)
    self.spawnTimer = 1.5
    PlaySound("Sounds/siren.wav", { volume = 0.5 })
    message(self, "WAVE " .. self.wave, self.toSpawn .. " drones inbound", 3.0)
    showStatus(self)
end

local function spawnDrone(self)
    local at = SPAWNS[math.random(1, #SPAWNS)]
    local drone = Instantiate(self.template, Vec3(at[1], at[2], at[3]))
    if not drone then
        return
    end
    drone:SetName("Drone")
    drone:Call("Setup", 1.0 + (self.wave - 1) * 0.12)
    self.drones[#self.drones + 1] = drone
    self.toSpawn = self.toSpawn - 1
    self.alive = self.alive + 1
    showStatus(self)
end

local function clearDrones(self)
    for _, drone in ipairs(self.drones) do
        if drone:IsValid() then
            drone:Destroy()
        end
    end
    self.drones = {}
    self.alive = 0
    self.toSpawn = 0
end

local function clearYard(self)
    clearDrones(self)
    self.run = self.run + 1
    self.breakTimer, self.messageTimer, self.hurt, self.heartbeat = 0, 0, 0, 0
    self.hitTimer, self.pointsTimer = 0, 0
    self.hud.hit:SetVisible(false)
    self.hud.points:SetVisible(false)
    for _, relay in ipairs(self.relays) do
        relay.marker:SetEnabled(false)
    end
    self.exit.marker:SetEnabled(false)
end

local function newGame(self)
    clearYard(self)
    self.wave, self.score, self.kills, self.links = 0, 0, 0, 0
    self.player:Call("Respawn")
    self.weapon:Call("Refill")
    if not self.mission then
        startWave(self)
        return
    end
    self.wave, self.toSpawn, self.spawnTimer = 1, 3, 0
    self.routeTimer = 0
    for _, relay in ipairs(self.relays) do
        relay.marker:SetEnabled(true)
        relay.progress = 0
    end
    showStatus(self)
end

local function distance(p, target)
    local dx, dz = target.pos.x - p.x, target.pos.z - p.z
    return math.sqrt(dx * dx + dz * dz)
end

local function updateMission(self, dt)
    local p = self.player:GetPosition()
    local target, metres
    if self.links == #self.relays then
        target, metres = self.exit, distance(p, self.exit)
    else
        for _, relay in ipairs(self.relays) do
            if relay.progress < LINK_SECONDS then
                local d = distance(p, relay)
                if not target or d < metres then target, metres = relay, d end
            end
        end
    end

    local inside = metres <= RADIUS and p.y < 2.5
    if inside and target == self.exit then
        self.state = "won"
        setPlaying(self, false)
        Input.SetCursorLocked(false)
        clearYard(self)
        self.score = self.score + 1000
        showStatus(self)
        PlaySound("Sounds/kill.wav")
        showCard(self, "EXTRACTED", "All relays linked   ·   " .. self.kills .. " drones down   ·   score " .. self.score)
        return
    elseif inside then
        -- A partial link persists: duck behind cover or change route without
        -- losing the seconds already earned under fire.
        target.progress = target.progress + dt
        if target.progress >= LINK_SECONDS then
            target.marker:SetEnabled(false)
            self.links = self.links + 1
            self.wave = self.wave + 1
            self.score = self.score + 500
            self.weapon:Call("AddReserve", 8, 3, 30)
            self.toSpawn = self.toSpawn + 2
            self.spawnTimer = 0.4
            self.exit.marker:SetEnabled(self.links == #self.relays)
            PlaySound("Sounds/siren.wav", { volume = 0.45 })
            message(self, target.name .. " linked", self.links == #self.relays and "Return to the green gate" or
                "Ammo replenished. Reinforcements inbound.", 1.7)
            self.routeTimer = 0
            showStatus(self)
            return
        end
    end

    self.routeTimer = self.routeTimer - dt
    if self.routeTimer > 0 then return end
    self.routeTimer = 0.06
    self.hud.transfer:SetValue((target.progress or 0) / LINK_SECONDS)
    if inside then
        self.hud.route:SetText(string.format("LINKING   /   %s      HOLD   %.1f s", target.name, LINK_SECONDS - target.progress))
    else
        local f, r = self.camera:GetForward(), self.camera:GetRight()
        local dx, dz = target.pos.x - p.x, target.pos.z - p.z
        local side = r.x * dx + r.z * dz
        local direction = (f.x * dx + f.z * dz < 0 and "BEHIND") or
            (math.abs(side) < metres * 0.18 and "AHEAD") or (side < 0 and "LEFT" or "RIGHT")
        self.hud.route:SetText(string.format("%s   /   %s      %d m    %s",
            target == self.exit and "EXTRACT" or "RELAY", target.name, math.ceil(metres), direction))
    end
end

local function resume(self)
    Input.SetCursorLocked(true)
    if not Input.IsCursorLocked() then
        return -- the window does not have the mouse yet; the next press tries again
    end
    PlaySound("Sounds/ui_click.wav", { volume = 0.6 })
    self.hud.card:SetVisible(false)
    if self.state ~= "paused" then newGame(self) end
    self.hud.task:SetVisible(self.mission)
    showPanels(self, true)
    self.state = "playing"
    setPlaying(self, true)
end

-- Player.lua
function PlayerHealth(self, health, maximum)
    if health < self.health then
        self.hurt = math.min(1.0, self.hurt + (self.health - health) / 30.0)
    end
    self.health = health
    self.hud.health:SetText(tostring(math.ceil(health)))
    self.hud.bar:SetValue(health / maximum)
end

-- Player.lua
function PlayerDied(self)
    self.state = "dead"
    setPlaying(self, false)
    Input.SetCursorLocked(false)
    PlaySound("Sounds/game_over.wav", { volume = 0.8 })
    local status = self.mission and (self.links .. " links") or ("Wave " .. self.wave)
    showCard(self, "YOU DIED", status .. "   ·   " .. self.kills .. " drones down   ·   score " .. self.score)
end

-- Drone.lua
function DroneKilled(self)
    self.alive = math.max(0, self.alive - 1)
    self.kills = self.kills + 1
    local points = 100 * self.wave
    self.score = self.score + points
    self.hud.points:SetText("+" .. points)
    self.hud.points:SetVisible(true)
    self.pointsTimer = 0.9
    PlaySound("Sounds/kill.wav", { volume = 0.5 })
    showStatus(self)
end

-- Weapon.lua: a round found a drone.
function ShowHit(self, kill)
    self.hud.hit:SetVisible(true)
    self.hitTimer = kill and 0.3 or 0.12
    -- A kill has its own sound (DroneKilled).
    if not kill then
        PlaySound("Sounds/hitmarker.wav", { volume = 0.6 })
    end
end

function OnUpdate(self, dt)
    if self.state ~= "playing" then
        readSensitivity(self)
        local clicks, alternate = self.hud.play:GetClicks(), self.hud.survival:GetClicks()
        if clicks ~= self.playClicks or alternate ~= self.survivalClicks then
            local second = alternate ~= self.survivalClicks
            self.playClicks, self.survivalClicks = clicks, alternate
            if self.state == "paused" and second then
                clearYard(self)
                self.state = "title"
                showCard(self, "LOCKDOWN", "Hold the three blue relays. Escape through the green gate.")
            else
                if self.state ~= "paused" then self.mission = not second end
                resume(self)
            end
        end
    elseif not Input.IsCursorLocked() then
        self.state = "paused"
        setPlaying(self, false)
        local status = self.mission and (self.links .. " links") or ("Wave " .. self.wave)
        showCard(self, "PAUSED", status .. "   ·   score " .. self.score)
    end

    if self.state == "playing" then
        if self.mission then
            updateMission(self, dt)
            if self.state == "won" then return end
        end
        if self.toSpawn > 0 then
            self.spawnTimer = self.spawnTimer - dt
            if self.spawnTimer <= 0 and self.alive < MAX_IN_AIR then
                spawnDrone(self)
                self.spawnTimer = SPAWN_GAP
            end
        elseif not self.mission and self.alive == 0 then
            if self.breakTimer <= 0 then
                self.breakTimer = BREAK
                self.weapon:Call("AddReserve", 16, 5, 60)
                message(self, "WAVE " .. self.wave .. " CLEARED", "Resupplied. Next wave incoming.", BREAK - 1.0)
            else
                self.breakTimer = self.breakTimer - dt
                if self.breakTimer <= 0 then
                    startWave(self)
                end
            end
        end

        if self.health < 30 and self.health > 0 then
            self.heartbeat = self.heartbeat - dt
            if self.heartbeat <= 0 then
                PlaySound("Sounds/heartbeat.wav", { volume = 0.8 })
                self.heartbeat = 0.9
            end
        end
    end

    self.hurt = approach(self.hurt, 0.0, 1.8, dt)
    self.hud.hurt:SetColor(0.75, 0.02, 0.0, math.min(0.55, self.hurt * 0.55 + (self.health < 30 and 0.12 or 0.0)))

    if self.hitTimer > 0 then
        self.hitTimer = self.hitTimer - dt
        if self.hitTimer <= 0 then
            self.hud.hit:SetVisible(false)
        end
    end
    if self.pointsTimer > 0 then
        self.pointsTimer = self.pointsTimer - dt
        if self.pointsTimer <= 0 then
            self.hud.points:SetVisible(false)
        end
    end
    if self.messageTimer > 0 then
        self.messageTimer = self.messageTimer - dt
        if self.messageTimer <= 0 then
            self.hud.message:SetVisible(false)
            self.hud.submessage:SetVisible(false)
        end
    end
end
