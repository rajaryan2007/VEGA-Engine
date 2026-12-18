-- The player's two weapons: a P-38 pistol and a bolt-action 7.62 rifle with a scope.
--
-- Hitscan: a shot is a ray from the eye along the view, spread a little from
-- the hip and almost not at all aimed. What it hits takes the damage through
-- TakeDamage (drones answer "hit" or "kill"); anything else gets a bullet hole
-- and sparks. The rig this script sits on sways with the mouse, bobs with the
-- walk and kicks with each shot; the weapon models hang under it.

local KEY_R, KEY_1, KEY_2 = 82, 49, 50
local MOUSE_LEFT, MOUSE_RIGHT = 0, 1

local WEAPONS = {
    {
        name = "P-38 PISTOL", model = "Pistol", flash = "Pistol Flash", port = "Pistol Port",
        slide = "Pistol Slide",
        damage = 34, interval = 0.14, magazine = 8, reserve = 48, reloadTime = 1.55,
        hipSpread = 0.012, aimSpread = 0.002, kick = 0.032, range = 150,
        hip = { 0.1, -0.13, -0.3 }, aim = { 0.0, -0.087, -0.26 }, fov = 74, aimFov = 60, scope = false,
        shot = "Sounds/pistol_shot.wav", reload = "Sounds/reload_pistol.wav", casing = 1.0,
    },
    {
        name = "7.62 RIFLE", model = "Rifle", flash = "Rifle Flash", port = "Rifle Port",
        damage = 140, interval = 1.1, magazine = 5, reserve = 25, reloadTime = 2.45,
        hipSpread = 0.03, aimSpread = 0.0, kick = 0.085, range = 400,
        hip = { 0.14, -0.17, -0.42 }, aim = { 0.0, -0.12, -0.3 }, fov = 74, aimFov = 18, scope = true,
        shot = "Sounds/rifle_shot.wav", reload = "Sounds/reload_rifle.wav", casing = 1.6,
    },
}

-- Surfaces that ring when hit; anything else is concrete, brick or asphalt.
local METAL = { "Container", "Barrel", "barrel", "Warehouse B", "trash", "generator", "propane", "utility",
    "aircon", "rack", "car", "Door", "Dock Edge", "Roof", "Drone", "Debris", "jerrycan", "extinguisher",
    "security", "lamp", "pipes", "tyre" }

local function lerp(a, b, t) return a + (b - a) * t end

local function approach(current, target, rate, dt)
    return current + (target - current) * math.min(1.0, rate * dt)
end

local function isMetal(name)
    for _, part in ipairs(METAL) do
        if string.find(name, part, 1, true) then
            return true
        end
    end
    return false
end

-- Euler angles that turn +Z onto the unit vector n (pitch about X first, then yaw).
local function faceAlong(n)
    return Vec3(-math.asin(math.max(-1, math.min(1, n.y))), math.atan(n.x, n.z), 0)
end

local function showAmmo(self)
    local w, s = WEAPONS[self.current], self.state[self.current]
    self.hud.weapon:SetText(w.name)
    self.hud.ammo:SetText(tostring(s.rounds))
    self.hud.ammo:SetColor(1, s.rounds == 0 and 0.35 or 0.96, s.rounds == 0 and 0.3 or 0.98, 1)
    self.hud.reserve:SetText("/ " .. s.reserve)
end

local function equip(self, index, now)
    if index == self.current and not now then
        return
    end
    if now then
        for i, s in ipairs(self.state) do
            s.entity:SetEnabled(i == index)
        end
        self.current = index
        showAmmo(self)
        return
    end
    -- Lower the weapon in hand; the other comes up when it is out of sight.
    self.pending = index
    self.switching = 0.5
    self.reloading = 0.0
    PlaySound("Sounds/switch_weapon.wav", { volume = 0.6 })
end

local function reload(self)
    local w, s = WEAPONS[self.current], self.state[self.current]
    if self.reloading > 0 or self.switching > 0 or s.rounds >= w.magazine or s.reserve <= 0 then
        return
    end
    self.reloading = w.reloadTime
    PlaySound(w.reload, { volume = 0.8 })
end

local function ejectCasing(self, w, s, right, up, forward)
    local casing = Instantiate(self.templates.casing, s.port:GetWorldPosition(),
        Vec3(math.random() * 3, math.random() * 3, 0))
    if not casing then
        return
    end
    casing:SetName("Casing")
    casing:SetScale(w.casing, w.casing, w.casing)
    local out = 1.6 + math.random() * 0.8
    local lift = 1.4 + math.random() * 0.8
    local pv = self.player:GetLinearVelocity()
    casing:SetLinearVelocity(pv.x + right.x * out + up.x * lift - forward.x * 0.4,
        pv.y + right.y * out + up.y * lift - forward.y * 0.4,
        pv.z + right.z * out + up.z * lift - forward.z * 0.4)
    casing:SetAngularVelocity((math.random() - 0.5) * 30, (math.random() - 0.5) * 30, (math.random() - 0.5) * 30)
end

local function offset(point, normal, distance)
    return Vec3(point.x + normal.x * distance, point.y + normal.y * distance, point.z + normal.z * distance)
end

local function impact(self, name, point, normal, distance)
    local facing = faceAlong(normal)
    local hole = Instantiate(self.templates.impact, offset(point, normal, 0.004), facing)
    if hole then
        hole:SetName("Bullet Hole")
    end
    local sparks = Instantiate(self.templates.sparks, offset(point, normal, 0.02), facing)
    if sparks then
        sparks:SetName("Sparks")
    end
    local metal = isMetal(name)
    local sound = metal and "Sounds/impact_metal_" or "Sounds/impact_concrete_"
    PlaySound(sound .. math.random(1, 3) .. ".wav", { volume = metal and 0.75 or 0.85,
        pitch = 0.9 + math.random() * 0.2, position = point })
    if metal and distance > 6 and math.random() < 0.3 then
        PlaySound("Sounds/ricochet.wav", { volume = 0.5, pitch = 0.85 + math.random() * 0.3, position = point })
    end
end

local function fire(self)
    local w, s = WEAPONS[self.current], self.state[self.current]
    if s.rounds <= 0 then
        PlaySound("Sounds/dry_fire.wav", { volume = 0.7 })
        self.cooldown = 0.25
        reload(self)
        return
    end
    s.rounds = s.rounds - 1
    self.cooldown = w.interval
    showAmmo(self)

    -- From the eye along the view, spread in the view's plane.
    local eye, forward = self.camera:GetWorldPosition(), self.camera:GetForward()
    local right, up = self.camera:GetRight(), self.camera:GetUp()
    local spread = lerp(w.hipSpread, w.aimSpread, self.aim)
    local sx, sy = (math.random() * 2 - 1) * spread, (math.random() * 2 - 1) * spread
    local dir = Vec3(forward.x + right.x * sx + up.x * sy, forward.y + right.y * sx + up.y * sy,
        forward.z + right.z * sx + up.z * sy)
    local length = dir:Length()
    dir = Vec3(dir.x / length, dir.y / length, dir.z / length)

    PlaySound(w.shot, { volume = 0.95, pitch = 0.96 + math.random() * 0.08 })
    self.flashTime = 0.05
    s.flash:SetEnabled(true)
    s.flash:SetRotation(0, 0, math.random() * math.pi * 2)
    self.recoil = 1.0
    self.player:Call("Kick", w.kick * (1.0 - 0.4 * self.aim), (math.random() - 0.5) * w.kick * 0.4)
    ejectCasing(self, w, s, right, up, forward)

    local distance, hit, point, normal = RaycastWorld(eye, dir, w.range, self.player)
    if not hit then
        return
    end
    local result = hit:Call("TakeDamage", w.damage, point.x, point.y, point.z, dir.x, dir.y, dir.z)
    if result then
        self.game:Call("ShowHit", result == "kill")
        return
    end
    impact(self, hit:GetName(), point, normal, distance)
end

function OnCreate(self)
    self.player = Find("Player")
    self.camera = Find("Camera")
    self.game = Find("Game")
    self.templates = { impact = Find("Template Impact"), sparks = Find("Template Sparks"),
        casing = Find("Template Casing") }
    self.hud = { ammo = Find("HUD Ammo"), reserve = Find("HUD Reserve"), weapon = Find("HUD Weapon"),
        scope = Find("HUD Scope") }
    self.crosshair = { Find("HUD Cross Top"), Find("HUD Cross Bottom"), Find("HUD Cross Left"),
        Find("HUD Cross Right") }

    self.state = {}
    for i, w in ipairs(WEAPONS) do
        self.state[i] = { rounds = w.magazine, reserve = w.reserve, entity = Find(w.model),
            flash = Find(w.flash), port = Find(w.port), slide = w.slide and Find(w.slide) or nil }
    end
    self.current = 1
    self.cooldown = 0.0
    self.reloading = 0.0
    self.switching = 0.0
    self.pending = nil
    self.aim = 0.0
    self.flashTime = 0.0
    self.recoil = 0.0
    self.sway = { x = 0.0, y = 0.0 }
    self.firing = false
    self.walk = 0.0
    self.enabled = false
    showAmmo(self)
end

-- Game.lua: the trigger works only while a round is on.
function SetArmed(self, armed)
    self.enabled = armed
    -- The click that started or resumed the round is not a shot: wait for the button to come up.
    self.firing = true
end

-- Game.lua, on a restart: full magazines, the pistol in hand.
function Refill(self)
    for i, w in ipairs(WEAPONS) do
        self.state[i].rounds = w.magazine
        self.state[i].reserve = w.reserve
    end
    self.reloading = 0.0
    equip(self, 1, true)
end

-- Game.lua, between waves: a resupply.
function AddReserve(self, pistol, rifle)
    self.state[1].reserve = self.state[1].reserve + pistol
    self.state[2].reserve = self.state[2].reserve + rifle
    showAmmo(self)
end

function OnUpdate(self, dt)
    if dt <= 0 then
        return
    end
    local w, s = WEAPONS[self.current], self.state[self.current]
    local alive = self.player:Call("IsAlive")
    local active = self.enabled and alive and Input.IsCursorLocked()

    self.cooldown = math.max(0.0, self.cooldown - dt)
    if self.flashTime > 0 then
        self.flashTime = self.flashTime - dt
        if self.flashTime <= 0 then
            s.flash:SetEnabled(false)
        end
    end

    if self.switching > 0 then
        local before = self.switching
        self.switching = self.switching - dt
        if before > 0.25 and self.switching <= 0.25 then
            equip(self, self.pending, true)
            w, s = WEAPONS[self.current], self.state[self.current]
        end
    end

    if self.reloading > 0 then
        self.reloading = self.reloading - dt
        if self.reloading <= 0 then
            local take = math.min(w.magazine - s.rounds, s.reserve)
            s.rounds = s.rounds + take
            s.reserve = s.reserve - take
            showAmmo(self)
        end
    end

    local busy = self.reloading > 0 or self.switching > 0
    if active then
        local trigger = Input.IsMouseButtonPressed(MOUSE_LEFT)
        -- Both weapons are semi-automatic: one shot per pull.
        if trigger and not self.firing and self.cooldown <= 0 and not busy then
            fire(self)
        end
        self.firing = trigger
        if Input.IsKeyPressed(KEY_R) then reload(self) end
        if Input.IsKeyPressed(KEY_1) and not busy then equip(self, 1) end
        if Input.IsKeyPressed(KEY_2) and not busy then equip(self, 2) end
        local wheel = Input.GetMouseWheel()
        if wheel ~= 0 and not busy then
            equip(self, self.current == 1 and 2 or 1)
        end
        if s.rounds == 0 and s.reserve > 0 and not busy and self.cooldown <= 0 then
            reload(self)
        end
    end

    -- Aim down sights.
    local aiming = active and not busy and Input.IsMouseButtonPressed(MOUSE_RIGHT)
    self.aim = approach(self.aim, aiming and 1.0 or 0.0, 12.0, dt)
    local scoped = w.scope and self.aim > 0.92
    self.hud.scope:SetVisible(scoped)
    -- Through the scope the rifle is behind the eye: only the scope's view is drawn.
    s.entity:SetEnabled(not scoped)
    self.camera:SetFieldOfView(lerp(w.fov, w.aimFov, w.scope and (scoped and 1.0 or 0.0) or self.aim))
    self.player:Call("SetLookScale", scoped and 0.3 or lerp(1.0, 0.75, self.aim))
    for _, tick in ipairs(self.crosshair) do
        tick:SetVisible(self.aim < 0.5 and active)
    end

    -- Sway: the weapon lags the look a little, and drifts with the walk.
    local dx, dy = 0, 0
    if active then
        dx, dy = Input.GetMouseDelta()
    end
    local steady = lerp(1.0, 0.15, self.aim)
    self.sway.x = approach(self.sway.x, math.max(-1, math.min(1, -dx * 0.01)) * 0.02 * steady, 10.0, dt)
    self.sway.y = approach(self.sway.y, math.max(-1, math.min(1, dy * 0.01)) * 0.02 * steady, 10.0, dt)
    local speed, grounded = self.player:Call("GetSpeed")
    self.walk = self.walk + (speed or 0) * dt * 2.2
    local walkAmount = grounded and math.min(1.0, (speed or 0) / 4.3) * steady or 0.0
    local bobX = math.sin(self.walk) * 0.012 * walkAmount
    local bobY = -math.abs(math.cos(self.walk)) * 0.01 * walkAmount

    self.recoil = approach(self.recoil, 0.0, 14.0, dt)
    local lower = 0.0
    if self.reloading > 0 then
        lower = math.sin(math.min(1.0, (w.reloadTime - self.reloading) / w.reloadTime) * math.pi) * 0.6
    elseif self.switching > 0 then
        lower = math.sin(math.min(1.0, (0.5 - self.switching) / 0.5) * math.pi)
    end

    self:SetPosition(lerp(w.hip[1], w.aim[1], self.aim) - w.hip[1] + self.sway.x + bobX,
        lerp(w.hip[2], w.aim[2], self.aim) - w.hip[2] + self.sway.y + bobY - lower * 0.12,
        lerp(w.hip[3], w.aim[3], self.aim) - w.hip[3] + self.recoil * 0.035)
    self:SetRotation(self.recoil * 0.06 * (1.0 - 0.6 * self.aim) - lower * 0.6, self.sway.x * 2.0,
        lower * 0.35)
    if s.slide then
        s.slide:SetPosition(0, 0, self.recoil > 0.55 and 0.032 or 0.0)
    end
end
