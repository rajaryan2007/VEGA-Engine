-- The round: the title card, waves of drones, the score, pausing, death and restart.
--
-- Everything the HUD shows passes through here, except the ammunition, which
-- Weapon.lua keeps. The mouse belongs to the game only while the cursor is
-- locked: Escape (or the window losing focus) releases it, which pauses. The
-- card shown then has the Play button and the mouse sensitivity slider.

local BREAK = 6.0 -- seconds between waves
-- The slider's ends, in Counter-Strike sensitivity units (Player.lua).
local SENSITIVITY_MIN, SENSITIVITY_MAX, SENSITIVITY_DEFAULT = 0.2, 5.0, 1.6
local SPAWN_GAP = 1.6
local MAX_IN_AIR = 6
local SPAWNS = {
    { -26, 9, -20 }, { 0, 11, -21 }, { 26, 10, -20 }, { 28, 9, -2 }, { -28, 9, 0 }, { 22, 10, 20 }, { -22, 9, 20 },
}

local function approach(current, target, rate, dt)
    return current + (target - current) * math.min(1.0, rate * dt)
end

local function waveSize(wave) return math.min(3 + (wave - 1) * 2, 16) end

function OnCreate(self)
    self.player = Find("Player")
    self.weapon = Find("Weapon Rig")
    self.template = Find("Template Drone")
    self.hud = {
        card = Find("HUD Card"), title = Find("HUD Title"), tagline = Find("HUD Tagline"),
        play = Find("HUD Play"), controls = Find("HUD Controls"),
        sensitivity = Find("HUD Sensitivity"), sensitivityValue = Find("HUD Sensitivity Value"),
        wave = Find("HUD Wave"), drones = Find("HUD Drones"), score = Find("HUD Score"),
        health = Find("HUD Health Value"), bar = Find("HUD Health Bar"), hurt = Find("HUD Hurt"),
        hit = Find("HUD Hit"), points = Find("HUD Points"),
        message = Find("HUD Message"), submessage = Find("HUD Submessage"),
    }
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
    self.hud.sensitivity:SetValue((SENSITIVITY_DEFAULT - SENSITIVITY_MIN) / (SENSITIVITY_MAX - SENSITIVITY_MIN))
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

local function showCard(self, title, tagline, button, controls)
    self.hud.card:SetVisible(true)
    self.hud.title:SetText(title)
    self.hud.tagline:SetText(tagline)
    self.hud.play:SetText(button)
    self.hud.controls:SetVisible(controls)
end

-- The slider on the card, read while it is up; the player turns by it at once.
local function readSensitivity(self)
    local value = SENSITIVITY_MIN + self.hud.sensitivity:GetValue() * (SENSITIVITY_MAX - SENSITIVITY_MIN)
    self.hud.sensitivityValue:SetText(string.format("%.2f", value))
    self.player:Call("SetSensitivity", value)
end

local function showStatus(self)
    self.hud.wave:SetText("WAVE " .. math.max(1, self.wave))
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

local function newGame(self)
    clearDrones(self)
    self.wave, self.score, self.kills = 0, 0, 0
    self.player:Call("Respawn")
    self.weapon:Call("Refill")
    startWave(self)
end

local function resume(self)
    Input.SetCursorLocked(true)
    if not Input.IsCursorLocked() then
        return -- the window does not have the mouse yet; the next press tries again
    end
    PlaySound("Sounds/ui_click.wav", { volume = 0.6 })
    self.hud.card:SetVisible(false)
    if self.state == "title" or self.state == "dead" then
        newGame(self)
    end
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
    showCard(self, "YOU DIED", "Wave " .. self.wave .. "   ·   " .. self.kills .. " drones down   ·   score " ..
        self.score, "TRY AGAIN", false)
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
    if self.state == "title" or self.state == "dead" or self.state == "paused" then
        readSensitivity(self)
        local clicks = self.hud.play:GetClicks()
        if clicks ~= self.playClicks then
            self.playClicks = clicks
            resume(self)
        end
    elseif self.state == "playing" and not Input.IsCursorLocked() then
        self.state = "paused"
        setPlaying(self, false)
        showCard(self, "PAUSED", "Wave " .. self.wave .. "   ·   score " .. self.score, "RESUME", true)
    end

    if self.state == "playing" then
        if self.toSpawn > 0 then
            self.spawnTimer = self.spawnTimer - dt
            if self.spawnTimer <= 0 and self.alive < MAX_IN_AIR then
                spawnDrone(self)
                self.spawnTimer = SPAWN_GAP
            end
        elseif self.alive == 0 then
            if self.breakTimer <= 0 then
                self.breakTimer = BREAK
                self.weapon:Call("AddReserve", 16, 5)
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
