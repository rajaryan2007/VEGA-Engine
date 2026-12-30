-- Pistol 43, scoped bolt-action rifle and automatic AK-47.
--
-- Hitscan: a shot is a ray from the eye along the view, spread a little from
-- the hip and almost not at all aimed. What it hits takes the damage through
-- TakeDamage (drones answer "hit" or "kill"); anything else gets a bullet hole
-- and sparks. The rig this script sits on sways with the mouse, bobs with the
-- walk and kicks with each shot. The pistol has its own skinned animation clips;
-- the rifles use tracks for the hands, magazine and action.

local KEY_R, KEY_F, KEY_1 = 82, 70, 49
local MOUSE_LEFT, MOUSE_RIGHT = 0, 1

-- ── animations ───────────────────────────────────────────────────────────────
-- A track is a list of keys { time, values... }, eased between keys. "gun" turns
-- the weapon about its grip (offset x, y, z, then pitch, yaw, roll), "arm" moves
-- the support arm the same way, "mag" rocks the AK magazine out of the well,
-- "bolt" turns the rifle's bolt handle up and draws it
-- back (radians, metres). Events fire once, when the clock passes them. Times are
-- seconds, matched to the sounds' own clacks (Tools/make_sounds.py).

local REST6 = { 0, 0, 0, 0, 0, 0 }

local function key(t, values)
    local k = { t }
    for _, v in ipairs(values) do k[#k + 1] = v end
    return k
end

local PISTOL_RELOAD = { clip = "Reload", length = 40 / 24, sound = "Sounds/reload_pistol.wav" }
local PISTOL_EMPTY = { clip = "ReloadEmpty", length = 52 / 24, sound = "Sounds/reload_empty.wav" }
local PISTOL_FIRE = { clip = "Fire", length = 17 / 60 }
local INSPECT = { clip = "Inspect", length = 104 / 24 }

local AK_CANT = { 0.017, 0.066, -0.07, 0.09, 0.35, -0.43 }
local AK_RELOAD = {
    length = 2.12,
    sound = "Sounds/reload_ak.wav",
    gun = { key(0, REST6), key(0.29, AK_CANT), key(0.57, { 0.022, 0.043, -0.068, 0.04, 0.32, -0.39 }),
        key(1.16, AK_CANT), key(1.25, { 0.012, 0.082, -0.07, 0.13, 0.34, -0.43 }),
        key(1.54, { -0.03, 0.03, -0.04, 0.06, 0.13, 0.28 }),
        key(1.74, { -0.03, 0.02, -0.016, 0.02, 0.12, 0.26 }), key(2.12, REST6) },
    -- Pitch about the front catch, then drop clear. The replacement enters
    -- from below at an angle and rocks home.
    mag = { { 0, 0, 0, 0 }, { 0.3, 0, 0, 0 }, { 0.45, -0.028, -0.02, 0.46 },
        { 0.66, -0.31, -0.05, 0.5 }, { 0.83, -0.19, -0.06, 0.44 },
        { 1.07, -0.01, -0.013, 0.36 }, { 1.22, 0, 0, 0 } },
    arm = { key(0, REST6), key(0.19, { -0.06, -0.07, 0.14, 0.12, 0.15, 0 }),
        key(0.3, { -0.013, -0.14, 0.19, 0.06, 0, -0.12 }),
        key(0.46, { -0.027, -0.18, 0.132, 0.16, 0, -0.15 }),
        key(0.66, { -0.082, -0.4, 0.17, 0.08, 0.1, -0.14 }),
        key(0.83, { -0.023, -0.32, 0.11, 0.14, 0, -0.15 }),
        key(1.07, { -0.014, -0.145, 0.148, 0.1, 0, -0.16 }),
        key(1.22, { -0.012, -0.138, 0.194, 0.06, 0, -0.12 }),
        key(1.38, { -0.04, -0.16, 0.18, 0.2, 0, -0.13 }),
        key(1.53, { 0.066, 0.015, 0.226, 0.1, 0.12, -0.1 }),
        key(1.66, { 0.066, 0.015, 0.305, 0.1, 0.12, -0.1 }),
        key(1.81, { 0.09, -0.115, 0.19, 0.15, 0.15, 0 }), key(2.06, REST6) },
    carrier = { { 0, 0 }, { 1.53, 0 }, { 1.66, 0.079 }, { 1.72, 0.079 }, { 1.78, 0 } },
    events = { { 0.45, "drop" } },
}

local RIFLE_CANT = { -0.035, 0.036, -0.15, 0.035, 0.28, -0.35 }
local BOLT_OPEN, BOLT_BACK = 1.3, 0.075
local function pressTrack()
    local above = { -0.045, 0.058, 0.265, 0, 0, -0.22 }
    local track = { key(0, REST6), key(0.2, { -0.11, -0.105, 0.13, -0.18, 0.14, -0.35 }),
        key(0.39, { -0.14, 0.05, 0.29, 0, 0.12, -0.32 }) }
    for _, round in ipairs({ 0.6, 0.85, 1.1, 1.35, 1.6 }) do
        track[#track + 1] = key(round - 0.09, above)
        track[#track + 1] = key(round, { -0.022, 0.015, 0.25, 0.06, 0, -0.08 })
    end
    track[#track + 1] = key(1.73, above)
    track[#track + 1] = key(1.88, { -0.11, -0.035, 0.2, -0.1, 0.15, -0.3 })
    track[#track + 1] = key(2.12, REST6)
    return track
end
local RIFLE_RELOAD = {
    length = 2.45,
    sound = "Sounds/reload_rifle.wav",
    gun = { key(0, REST6), key(0.32, RIFLE_CANT),
        key(1.62, { -0.04, 0.025, -0.14, 0.01, 0.25, -0.32 }), key(1.96, RIFLE_CANT),
        key(2.2, { -0.01, 0.008, -0.04, 0.07, 0.12, -0.1 }), key(2.45, REST6) },
    bolt = { { 0, 0, 0 }, { 0.05, 0, 0 }, { 0.12, BOLT_OPEN, 0 }, { 0.27, BOLT_OPEN, BOLT_BACK },
        { 1.86, BOLT_OPEN, BOLT_BACK }, { 1.98, BOLT_OPEN, 0 }, { 2.1, BOLT_OPEN, 0 }, { 2.2, 0, 0 } },
    arm = pressTrack(),
    events = {},
}

-- After each rifle shot: up, back (the case flies out), forward, down.
local CYCLE_CANT = { 0, 0, 0, 0.04, 0, -0.12 }
local BOLT_CYCLE = {
    length = 0.95,
    gun = { key(0, REST6), key(0.25, CYCLE_CANT), key(0.75, CYCLE_CANT), key(0.95, REST6) },
    bolt = { { 0, 0, 0 }, { 0.22, 0, 0 }, { 0.3, BOLT_OPEN, 0 }, { 0.42, BOLT_OPEN, BOLT_BACK },
        { 0.55, BOLT_OPEN, BOLT_BACK }, { 0.66, BOLT_OPEN, 0 }, { 0.74, 0, 0 } },
    events = { { 0.22, "cycle" }, { 0.4, "eject" } },
}

local WEAPONS = {
    {
        name = "PISTOL 43", model = "Pistol", flash = "Pistol Flash", port = "Pistol Port",
        skin = "Pistol 43", emptyReload = PISTOL_EMPTY,
        damage = 34, interval = 0.14, magazine = 8, reserve = 48, reload = PISTOL_RELOAD,
        hipSpread = 0.012, aimSpread = 0.002, moveSpread = 0.03, kick = 0.032, range = 150,
        hip = { 0.012, -0.055, -0.044 }, aim = { -0.09, 0.052, -0.032 }, fov = 74, aimFov = 60,
        shot = "Sounds/pistol_shot.wav", casing = 1.0,
    },
    {
        name = "7.62 RIFLE", model = "Rifle", flash = "Rifle Flash", port = "Rifle Port",
        bolt = "Rifle Bolt", arm = "Rifle Arm Left", right = "Rifle Arm Right",
        damage = 140, interval = 1.1, magazine = 5, reserve = 25, reload = RIFLE_RELOAD, cycle = BOLT_CYCLE,
        hipSpread = 0.03, aimSpread = 0.0, moveSpread = 0.09, kick = 0.085, range = 400,
        hip = { 0.14, -0.16, -0.53 }, aim = { 0.0, -0.12, -0.44 }, fov = 74, aimFov = 18, scope = true,
        shot = "Sounds/rifle_shot.wav", casing = 1.6,
    },
    {
        name = "AK-47", model = "AK-47", flash = "AK Flash", port = "AK Port",
        mag = "AK Magazine", carrier = "AK Carrier", arm = "AK Arm Left", automatic = true,
        damage = 38, interval = 0.1, magazine = 30, reserve = 90, reload = AK_RELOAD,
        hipSpread = 0.016, aimSpread = 0.002, moveSpread = 0.045, kick = 0.027, range = 240,
        hip = { 0.145, -0.21, -0.45 }, aim = { 0, -0.122, -0.42 }, fov = 74, aimFov = 56,
        shot = "Sounds/ak_shot.wav", casing = 1.4,
    },
}

-- Surfaces that ring when hit; anything else is concrete, brick or asphalt.
local METAL = { "Container", "Barrel", "barrel", "Warehouse B", "trash", "generator", "propane", "utility",
    "aircon", "rack", "car", "Door", "Dock Edge", "Roof", "Drone", "Debris", "jerrycan", "extinguisher",
    "security", "lamp", "pipes", "tyre" }

local function lerp(a, b, t) return a + (b - a) * t end

local function approach(current, target, rate, dt)
    return target + (current - target) * math.exp(-rate * dt)
end

-- The values of a track at time t: eased between the keys either side, held past the ends.
local function sample(track, t)
    local out = {}
    local first, last = track[1], track[#track]
    if t <= first[1] or t >= last[1] then
        local k = t <= first[1] and first or last
        for i = 2, #k do out[i - 1] = k[i] end
        return out
    end
    for i = 2, #track do
        local b = track[i]
        if t < b[1] then
            local a = track[i - 1]
            local u = (t - a[1]) / (b[1] - a[1])
            u = u * u * (3 - 2 * u)
            for j = 2, #a do out[j - 1] = lerp(a[j], b[j], u) end
            return out
        end
    end
    return out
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

-- The camera's turn, for things that leave the weapon and should start lined up with it.
local function viewTurn(self)
    local f = self.camera:GetForward()
    return Vec3(math.asin(math.max(-1, math.min(1, f.y))), math.atan(-f.x, -f.z), 0)
end

local function showAmmo(self)
    local w, s = WEAPONS[self.current], self.state[self.current]
    self.hud.weapon:SetText(w.name)
    self.hud.ammo:SetText(tostring(s.rounds))
    self.hud.ammo:SetColor(1, s.rounds == 0 and 0.35 or 0.96, s.rounds == 0 and 0.3 or 0.98, 1)
    self.hud.reserve:SetText("/ " .. s.reserve)
end

local function pose(s, anim, t)
    if s.skin then
        if not anim then s.skin:PlayAnimation("Fire", 0) end
        s.skin:SeekAnimation(t)
        return
    end
    local gun = anim and sample(anim.gun, t) or REST6
    s.entity:SetRotation(gun[4], gun[5], gun[6])
    s.animOffset = gun
    local arm = anim and anim.arm and sample(anim.arm, t) or REST6
    if s.mag then
        local mag = anim and sample(anim.mag, t) or REST6
        s.mag:SetPosition(0, s.magRest.y + mag[1], s.magRest.z + mag[2])
        s.mag:SetRotation(mag[3], 0, 0)
        s.mag:SetEnabled(not anim or t < 0.45 or t >= 0.66)
    else
        local bolt = anim and sample(anim.bolt, t) or REST6
        s.bolt:SetPosition(s.boltRest.x, s.boltRest.y, s.boltRest.z + bolt[2])
        s.bolt:SetRotation(0, 0, bolt[1])
        -- Keep the firing hand on the handle through both the lift and pull.
        local lift = bolt[1] / BOLT_OPEN
        s.right:SetPosition(0.026 * lift, 0.103 * lift, bolt[2] - 0.054 * lift)
        s.right:SetRotation(0, 0, lift * 0.17)
    end
    s.arm:SetPosition(arm[1], s.armRest.y + arm[2], s.armRest.z + arm[3])
    s.arm:SetRotation(arm[4], arm[5], arm[6])
end

local function play(self, anim)
    if anim.clip then
        self.state[self.current].skin:PlayAnimation(anim.clip, 0)
    end
    self.anim = anim
    self.animTime = 0.0
    self.animEvent = 1
end

local function stopAnimation(self)
    self.anim = nil
    pose(self.state[self.current], nil, 0)
end

local function equip(self, index, now)
    if index == self.current and not now then
        return
    end
    if now then
        stopAnimation(self)
        for i, s in ipairs(self.state) do
            s.entity:SetEnabled(i == index)
        end
        self.current = index
        showAmmo(self)
        return
    end
    -- Lower the weapon in hand; the other comes up when it is out of sight.
    stopAnimation(self)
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
    local action = s.rounds == 0 and w.emptyReload or w.reload
    self.reloading = action.length
    play(self, action)
    PlaySound(action.sound, { volume = 0.8 })
end

local function ejectCasing(self, w, s)
    local right, up, forward = self.camera:GetRight(), self.camera:GetUp(), self.camera:GetForward()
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

local function dropMagazine(self, s)
    pose(s, self.anim, self.animTime)
    local mag = Instantiate(self.templates.magazine, s.mag:GetWorldPosition(), viewTurn(self))
    if not mag then
        return
    end
    mag:SetName("Magazine")
    local pv = self.player:GetLinearVelocity()
    local down = self.camera:GetUp()
    mag:SetLinearVelocity(pv.x - down.x * 1.5, pv.y - down.y * 1.5, pv.z - down.z * 1.5)
    mag:SetAngularVelocity((math.random() - 0.5) * 6, (math.random() - 0.5) * 6, (math.random() - 0.5) * 6)
end

local function onEvent(self, name)
    local w, s = WEAPONS[self.current], self.state[self.current]
    if name == "drop" then
        dropMagazine(self, s)
    elseif name == "cycle" then
        PlaySound("Sounds/bolt_cycle.wav", { volume = 0.75 })
    elseif name == "eject" then
        ejectCasing(self, w, s)
    end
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
    -- Moving throws the aim off, more the faster: stop to shoot straight.
    local speed = self.player:Call("GetSpeed") or 0
    local spread = lerp(w.hipSpread, w.aimSpread, self.aim) + w.moveSpread * math.min(1.0, speed / 6.4)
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
    -- A self-loader throws its case at once; the bolt action when the bolt is worked.
    if w.cycle then
        play(self, w.cycle)
    else
        if s.skin then play(self, PISTOL_FIRE) end
        ejectCasing(self, w, s)
    end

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
        casing = Find("Template Casing"), magazine = Find("Template Magazine") }
    self.hud = { ammo = Find("HUD Ammo"), reserve = Find("HUD Reserve"), weapon = Find("HUD Weapon"),
        scope = Find("HUD Scope") }
    self.crosshair = { Find("HUD Cross Top"), Find("HUD Cross Bottom"), Find("HUD Cross Left"),
        Find("HUD Cross Right") }

    self.state = {}
    for i, w in ipairs(WEAPONS) do
        local s = { rounds = w.magazine, reserve = w.reserve, entity = Find(w.model), flash = Find(w.flash),
            port = Find(w.port), right = w.right and Find(w.right), animOffset = REST6 }
        s.skin = w.skin and Find(w.skin)
        s.arm = w.arm and Find(w.arm)
        s.armRest = s.arm and s.arm:GetPosition()
        s.carrier = w.carrier and Find(w.carrier)
        s.mag = w.mag and Find(w.mag) or nil
        s.magRest = s.mag and s.mag:GetPosition()
        s.bolt = w.bolt and Find(w.bolt) or nil
        if s.bolt then
            s.boltRest = s.bolt:GetPosition()
        end
        pose(s, nil, 0)
        self.state[i] = s
    end
    self.current = 1
    self.cooldown = 0.0
    self.reloading = 0.0
    self.switching = 0.0
    self.pending = nil
    self.anim = nil
    self.animTime = 0.0
    self.animEvent = 1
    self.aim = 0.0
    self.flashTime = 0.0
    self.recoil = 0.0
    self.sway = { x = 0.0, y = 0.0 }
    self.strafe = 0.0
    self.active = false
    self.firing = false
    self.inspectHeld = false
    self.walk = 0.0
    self.enabled = false
    showAmmo(self)
end

-- Game.lua: the trigger works only while a round is on.
function SetArmed(self, armed)
    self.enabled = armed
    -- The click that started or resumed the round is not a shot: wait for the button to come up.
    self.waitForRelease = true
end

-- Game.lua, on a restart: full magazines, the pistol in hand.
function Refill(self)
    for i, w in ipairs(WEAPONS) do
        self.state[i].rounds = w.magazine
        self.state[i].reserve = w.reserve
    end
    self.reloading, self.switching, self.cooldown, self.flashTime = 0, 0, 0, 0
    self.recoil, self.aim, self.strafe, self.walk = 0, 0, 0, 0
    self.sway.x, self.sway.y = 0, 0
    self.pending = nil
    for _, s in ipairs(self.state) do
        s.flash:SetEnabled(false)
        if s.carrier then s.carrier:SetPosition(0, 0, 0) end
    end
    equip(self, 1, true)
end

-- Game.lua, between waves: a resupply.
function AddReserve(self, pistol, rifle, ak)
    self.state[1].reserve = self.state[1].reserve + pistol
    self.state[2].reserve = self.state[2].reserve + rifle
    self.state[3].reserve = self.state[3].reserve + ak
    showAmmo(self)
end

local function advanceAnimation(self, dt)
    if not self.anim then
        return
    end
    local anim = self.anim
    self.animTime = self.animTime + dt
    while anim.events and anim.events[self.animEvent] and self.animTime >= anim.events[self.animEvent][1] do
        onEvent(self, anim.events[self.animEvent][2])
        self.animEvent = self.animEvent + 1
    end
    if self.animTime >= anim.length then
        stopAnimation(self)
    end
end

function OnUpdate(self, dt)
    if dt <= 0 or not self.enabled or not Input.IsCursorLocked() then
        self.active = false
        return
    end
    local w, s = WEAPONS[self.current], self.state[self.current]

    -- A 100 ms interval spans twelve 120 Hz ticks; float dt leaves a few
    -- nanoseconds over, which must not delay every automatic shot a whole tick.
    self.cooldown = self.cooldown - dt
    if self.cooldown < 1e-7 then self.cooldown = 0 end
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
    advanceAnimation(self, dt)

    local trigger = Input.IsMouseButtonPressed(MOUSE_LEFT)
    local inspect = Input.IsKeyPressed(KEY_F)
    local zoom = Input.IsMouseButtonPressed(MOUSE_RIGHT)
    if not trigger then self.waitForRelease = false end
    if self.anim == INSPECT and zoom then stopAnimation(self) end
    if self.reloading <= 0 and self.switching <= 0 and self.anim ~= BOLT_CYCLE then
        local wheel = Input.GetMouseWheel()
        local slot = self.current
        for i = 1, #WEAPONS do
            if Input.IsKeyPressed(KEY_1 + i - 1) then
                slot = i
                break
            end
        end
        if wheel ~= 0 then
            slot = (self.current - 1 + (wheel > 0 and -1 or 1)) % #WEAPONS + 1
        end
        if slot ~= self.current then
            equip(self, slot)
        elseif s.rounds == 0 and s.reserve > 0 and self.cooldown <= 0 then
            reload(self)
        elseif trigger and not self.waitForRelease and (w.automatic or not self.firing) and self.cooldown <= 0 then
            fire(self)
        elseif Input.IsKeyPressed(KEY_R) then
            reload(self)
        elseif s.skin and not self.anim and inspect and not self.inspectHeld and not zoom then
            play(self, INSPECT)
        end
    end
    self.firing, self.inspectHeld = trigger, inspect
    local aiming = self.switching <= 0 and (not self.anim or self.anim == PISTOL_FIRE) and zoom
    self.aim = approach(self.aim, aiming and 1.0 or 0.0, 16.0, dt)
    self.active = true
end

-- The weapon in hand, placed every rendered frame: it moves with the look, which
-- also runs every frame (Player.lua), instead of stepping with the ticks.
function OnFrame(self, dt)
    local w, s = WEAPONS[self.current], self.state[self.current]
    local active = self.enabled and self.active
    if self.anim and active then
        pose(s, self.anim, self.animTime)
    end
    if s.skin then s.entity:SetRotation(0, 0, -0.28 * self.aim) end
    local scoped = active and w.scope == true and self.aim > 0.92
    self.hud.scope:SetVisible(scoped)
    -- Through the scope the rifle is behind the eye: only the scope's view is drawn.
    s.entity:SetEnabled(not scoped)
    local zoom = active and self.aim or 0
    if w.scope and not scoped then zoom = zoom * 0.38 end
    local fov = lerp(w.fov, w.aimFov, zoom)
    self.camera:SetFieldOfView(fov)
    self.player:Call("SetLookScale", math.tan(math.rad(fov * 0.5)) / math.tan(math.rad(w.fov * 0.5)))
    for _, tick in ipairs(self.crosshair) do
        tick:SetVisible(self.aim < 0.5 and active)
    end

    -- Sway: the weapon lags the look a little (by how fast it turns, not by
    -- how far this frame went, so it reads the same at any frame rate), trails
    -- a strafe, and drifts with the stride.
    local dx, dy = 0, 0
    if active and dt > 0 then
        dx, dy = Input.GetMouseDelta()
        dx, dy = dx / (dt * 60), dy / (dt * 60)
    end
    local steady = lerp(1.0, 0.15, self.aim)
    self.sway.x = approach(self.sway.x, math.max(-1, math.min(1, -dx * 0.01)) * 0.02 * steady, 10.0, dt)
    self.sway.y = approach(self.sway.y, math.max(-1, math.min(1, dy * 0.01)) * 0.02 * steady, 10.0, dt)
    local speed, grounded = self.player:Call("GetSpeed")
    local v, right = self.player:GetLinearVelocity(), self.camera:GetRight()
    local strafe = (v.x * right.x + v.z * right.z) / 6.4
    self.strafe = approach(self.strafe, strafe * steady, 8.0, dt)
    self.walk = self.walk + (speed or 0) * dt * 2.2
    local walkAmount = grounded and math.min(1.0, (speed or 0) / 6.4) * steady or 0.0
    local bobX = math.sin(self.walk) * 0.012 * walkAmount - self.strafe * 0.012
    local bobY = math.cos(self.walk * 2) * 0.005 * walkAmount

    self.recoil = approach(self.recoil, 0.0, 14.0, dt)
    local lower = 0.0
    if self.switching > 0 then
        lower = math.sin(math.min(1.0, (0.5 - self.switching) / 0.5) * math.pi)
    end

    local held = s.animOffset
    self:SetPosition(lerp(w.hip[1], w.aim[1], self.aim) - w.hip[1] + self.sway.x + bobX + held[1],
        lerp(w.hip[2], w.aim[2], self.aim) - w.hip[2] + self.sway.y + bobY - lower * 0.12 + held[2],
        lerp(w.hip[3], w.aim[3], self.aim) - w.hip[3] + self.recoil * 0.035 + held[3])
    self:SetRotation(self.recoil * 0.06 * (1.0 - 0.6 * self.aim) - lower * 0.6, self.sway.x * 2.0,
        lower * 0.35 - self.strafe * 0.06)
    if s.carrier then
        local back = self.anim and sample(self.anim.carrier, self.animTime)[1]
            or 0.079 * math.max(0, (self.recoil - 0.3) / 0.7)
        s.carrier:SetPosition(0, 0, back)
    end
end
