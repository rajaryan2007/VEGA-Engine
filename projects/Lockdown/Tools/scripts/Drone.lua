-- A security drone that has turned on the player.
--
-- It flies in over the wall to a point in the yard, then circles the player at
-- a stand-off distance, changing position every few seconds. When it can see
-- the player it winds up (its eye brightens, it beeps) and fires a burst of
-- bolts. Held in the player's sights it jinks aside now and then. Shot down,
-- it spins out of the air trailing sparks and explodes where it lands. The
-- body is kinematic: this script places it every tick, the engine draws it
-- between ticks, and the physics only answers rays and contacts.

local MAX_HEALTH = 100
local CRUISE = 5.5
local ACCEL = 3.0
local STANDOFF_MIN, STANDOFF_MAX = 7.0, 15.0
local ALTITUDE_MIN, ALTITUDE_MAX = 2.6, 7.0
local YARD_X, YARD_Z = 27.5, 20.0
local BOLT_SPEED = 24.0
local BOLT_DAMAGE = 7
local BURST = 3
local BURST_GAP = 0.14
local WINDUP = 0.7
local EYE = 2.5 -- the eye light at rest
local JINK_SPEED = 7.0
local JINK_COOLDOWN = 1.6
local FALL_TIME = 1.4 -- longest a downed drone falls before it blows up anyway

local function clamp(x, lo, hi) return math.max(lo, math.min(hi, x)) end

local function approach(current, target, rate, dt)
    return current + (target - current) * math.min(1.0, rate * dt)
end

local function length(x, y, z) return math.sqrt(x * x + y * y + z * z) end

function OnCreate(self)
    self.game = Find("Game")
    self.player = Find("Player")
    self.camera = Find("Camera")
    self.templates = { bolt = Find("Template Bolt"), explosion = Find("Template Explosion"),
        debris = Find("Template Debris"), sparks = Find("Template Sparks") }
    self.health = MAX_HEALTH
    self.speed = CRUISE
    self.vx, self.vy, self.vz = 0.0, 0.0, 0.0
    self.spin = 0.0
    self.yaw = 0.0
    self.time = math.random() * 10
    self.state = "arrive"
    self.target = { x = (math.random() * 2 - 1) * 18, y = 3.5 + math.random() * 3, z = (math.random() * 2 - 1) * 12 }
    self.retarget = 0.0
    self.cooldown = 2.0 + math.random() * 2.0
    self.windup = 0.0
    self.burst = 0
    self.burstTimer = 0.0
    self.flash = 0.0
    self.pitch, self.bank, self.arrival = 0.0, 0.0, 4.0
    self.jink, self.tracked = 0.0, 0.0
    self.falling = 0.0
    self.sparkTimer = 0.0
end

-- Game.lua: later waves send tougher, faster drones.
function Setup(self, toughness)
    self.health = MAX_HEALTH * toughness
    self.speed = CRUISE * (0.9 + 0.1 * toughness)
end

local function pickStation(self, p, eye)
    -- Somewhere round the player at a stand-off distance, not straight across the yard.
    local bearing = math.atan(p.x - eye.x, p.z - eye.z) + (math.random() * 2 - 1) * 1.1
    local distance = STANDOFF_MIN + math.random() * (STANDOFF_MAX - STANDOFF_MIN)
    self.target = {
        x = clamp(eye.x + math.sin(bearing) * distance, -YARD_X, YARD_X),
        y = ALTITUDE_MIN + math.random() * (ALTITUDE_MAX - ALTITUDE_MIN),
        z = clamp(eye.z + math.cos(bearing) * distance, -YARD_Z, YARD_Z),
    }
    self.retarget = 2.0 + math.random() * 2.5
end

local function canSee(self, p, eye)
    local dx, dy, dz = eye.x - p.x, eye.y - p.y, eye.z - p.z
    local d = length(dx, dy, dz)
    local _, hit = RaycastWorld(p, Vec3(dx / d, dy / d, dz / d), d + 0.5, self)
    return hit ~= nil and hit:GetName() == "Player", d
end

local function shoot(self, p, eye)
    local f, u = self:GetForward(), self:GetUp()
    -- Out of the gun under the nose, clear of the drone's own sphere.
    local from = Vec3(p.x + f.x * 0.75 - u.x * 0.16, p.y + f.y * 0.75 - u.y * 0.16, p.z + f.z * 0.75 - u.z * 0.16)
    local v = self.player:GetLinearVelocity()
    local dx, dy, dz = eye.x - from.x, eye.y - 0.15 - from.y, eye.z - from.z
    local lead = length(dx, dy, dz) / BOLT_SPEED * 0.6
    dx, dz = dx + v.x * lead, dz + v.z * lead
    local d = length(dx, dy, dz)
    local spread = 0.06
    dx = dx / d + (math.random() * 2 - 1) * spread
    dy = dy / d + (math.random() * 2 - 1) * spread
    dz = dz / d + (math.random() * 2 - 1) * spread
    d = length(dx, dy, dz)
    local bolt = Instantiate(self.templates.bolt, from)
    if bolt then
        bolt:SetName("Bolt")
        bolt:Call("Launch", dx / d, dy / d, dz / d, BOLT_SPEED, BOLT_DAMAGE)
    end
    PlaySound("Sounds/drone_shot.wav", { volume = 0.8, pitch = 0.94 + math.random() * 0.12, position = from })
end

local function explode(self, p)
    local explosion = Instantiate(self.templates.explosion, p)
    if explosion then
        explosion:SetName("Explosion")
    end
    for _ = 1, 7 do
        local piece = Instantiate(self.templates.debris,
            Vec3(p.x + (math.random() - 0.5) * 0.6, p.y + (math.random() - 0.5) * 0.3, p.z + (math.random() - 0.5) * 0.6),
            Vec3(math.random() * 6, math.random() * 6, 0))
        if piece then
            piece:SetName("Debris")
            piece:Call("Throw", self.vx, self.vy, self.vz)
        end
    end
    PlaySound("Sounds/explosion.wav", { volume = 1.0, pitch = 0.9 + math.random() * 0.2, position = p })
    self:Destroy()
end

local function spark(self, p)
    local sparks = Instantiate(self.templates.sparks, p, Vec3(math.random() * 6, math.random() * 6, 0))
    if sparks then
        sparks:SetName("Sparks")
    end
end

-- Shot down: it counts as a kill at once, and falls the rest of the way.
local function fall(self, dx, dz)
    self.state = "down"
    self.vx, self.vy, self.vz = self.vx + (dx or 0) * 4.0, self.vy + 2.0, self.vz + (dz or 0) * 4.0
    self.spin = (math.random() < 0.5 and -1 or 1) * 14.0
    self:SetLightIntensity(0)
    self:StopAudio()
    self.game:Call("DroneKilled")
end

local function updateFall(self, dt)
    local p = self:GetPosition()
    self.falling = self.falling + dt
    self.vy = self.vy - 14.0 * dt
    local speed = length(self.vx, self.vy, self.vz)
    local ahead = speed > 0 and RaycastWorld(p, Vec3(self.vx / speed, self.vy / speed, self.vz / speed),
        speed * dt + 0.45, self)
    if ahead or self.falling > FALL_TIME then
        explode(self, p)
        return
    end
    self:SetPosition(p.x + self.vx * dt, p.y + self.vy * dt, p.z + self.vz * dt)
    self.yaw = self.yaw + self.spin * dt
    self:SetRotation(self.pitch + self.falling * 2.1, self.yaw, self.bank + self.falling * 2.0)
    self.sparkTimer = self.sparkTimer - dt
    if self.sparkTimer <= 0 then
        spark(self, p)
        self.sparkTimer = 0.06
    end
end

-- Weapon.lua: a round hit at (px, py, pz), travelling along (dx, dy, dz).
function TakeDamage(self, amount, px, py, pz, dx, dy, dz)
    if self.health <= 0 then
        return nil
    end
    self.health = self.health - amount
    PlaySound("Sounds/drone_hit.wav", { volume = 0.9, pitch = 0.9 + math.random() * 0.2, position = Vec3(px, py, pz) })
    spark(self, Vec3(px, py, pz))
    if self.health <= 0 then
        fall(self, dx, dz)
        return "kill"
    end
    -- Knocked off its line and spun, and it knows where the player is now.
    self.vx, self.vy, self.vz = self.vx + (dx or 0) * 3.0, self.vy + 1.0, self.vz + (dz or 0) * 3.0
    self.spin = self.spin + (math.random() < 0.5 and -1 or 1) * 6.0
    self.flash = 1.0
    self.cooldown = math.min(self.cooldown, 0.8)
    return "hit"
end

function OnUpdate(self, dt)
    if dt <= 0 or self.game:Call("IsPaused") then
        return
    end
    if self.state == "down" then
        updateFall(self, dt)
        return
    end
    self.time = self.time + dt
    local p = self:GetPosition()
    local eye = self.player:GetWorldPosition()
    eye = Vec3(eye.x, eye.y + 0.72, eye.z)
    local alive = self.player:Call("IsAlive")

    -- Where to go.
    if self.state == "arrive" then
        self.arrival = self.arrival - dt
        if self.arrival <= 0 or length(self.target.x - p.x, self.target.y - p.y, self.target.z - p.z) < 2.0 then
            self.state = "hunt"
            pickStation(self, p, eye)
        end
    else
        self.retarget = self.retarget - dt
        if self.retarget <= 0 then
            pickStation(self, p, eye)
        end
        -- Give the player a window to land follow-ups. A drone committing to a
        -- burst cannot dodge, and it cannot react to a crosshair behind cover.
        self.jink = self.jink - dt
        if self.jink <= 0 and self.windup <= 0 and self.burst == 0 and alive then
            local look = self.camera:GetForward()
            local ex, ey, ez = p.x - eye.x, p.y - eye.y, p.z - eye.z
            local d = length(ex, ey, ez)
            local aimed = look.x * ex + look.y * ey + look.z * ez > 0.995 * d
            self.tracked = aimed and self.tracked + dt or 0
            if self.tracked >= 0.32 then
                self.tracked, self.jink = 0, JINK_COOLDOWN + math.random()
                if canSee(self, p, eye) then
                    local side = math.random() < 0.5 and -1 or 1
                    local hx, hz = -ez / d * side, ex / d * side
                    if not RaycastWorld(p, Vec3(hx, 0, hz), 2.8, self) then
                        self.vx, self.vz = self.vx + hx * JINK_SPEED, self.vz + hz * JINK_SPEED
                        self.vy = self.vy + 1.2
                    end
                end
            end
        else
            self.tracked = 0
        end
    end

    -- Steering: toward the station, slowing on arrival; away from what is in the way.
    local tx, ty, tz = self.target.x - p.x, self.target.y - p.y, self.target.z - p.z
    local td = length(tx, ty, tz)
    local want = self.speed * math.min(1.0, td / 3.0)
    if self.windup > 0 or self.burst > 0 then
        want = want * 0.25
    end
    local gx, gy, gz = 0, 0, 0
    if td > 0.01 then
        gx, gy, gz = tx / td * want, ty / td * want, tz / td * want
    end
    local speed = length(self.vx, self.vy, self.vz)
    if speed > 0.5 then
        local d, hit, _, normal = RaycastWorld(p, Vec3(self.vx / speed, self.vy / speed, self.vz / speed), 3.0, self)
        if hit and hit:GetName() ~= "Player" then
            local push = (3.0 - d) * 2.5
            gx, gy, gz = gx + normal.x * push, gy + normal.y * push + 1.5, gz + normal.z * push
        end
    end
    local below = RaycastWorld(p, Vec3(0, -1, 0), ALTITUDE_MIN, self)
    if below then
        gy = gy + (ALTITUDE_MIN - below) * 3.0
    end
    self.vx = approach(self.vx, gx, ACCEL, dt)
    self.vy = approach(self.vy, gy, ACCEL, dt)
    self.vz = approach(self.vz, gz, ACCEL, dt)

    local bob = math.sin(self.time * 2.1) * 0.12
    self:SetPosition(p.x + self.vx * dt, p.y + (self.vy + bob) * dt, p.z + self.vz * dt)

    -- Facing: the nose on the player, up or down as well as round, tilted into
    -- the way it flies, spun when hit.
    local face = math.atan(-(eye.x - p.x), -(eye.z - p.z))
    local turn = (face - self.yaw + math.pi) % (2 * math.pi) - math.pi
    self.spin = approach(self.spin, 0.0, 2.0, dt)
    self.yaw = self.yaw + turn * math.min(1.0, 4.0 * dt) + self.spin * dt
    local s, c = math.sin(self.yaw), math.cos(self.yaw)
    local ahead = -(self.vx * s + self.vz * c)
    local aside = self.vx * c - self.vz * s
    local level = length(eye.x - p.x, 0, eye.z - p.z)
    self.pitch = approach(self.pitch, math.atan(eye.y - p.y, level) * 0.7 - ahead * 0.05, 5.0, dt)
    self.bank = approach(self.bank, -aside * 0.06, 7.0, dt)
    self:SetRotation(self.pitch, self.yaw, self.bank)

    -- Attack: wind up while the player is in sight, then a burst.
    self.cooldown = self.cooldown - dt
    if self.burst > 0 then
        self.burstTimer = self.burstTimer - dt
        if self.burstTimer <= 0 then
            shoot(self, self:GetPosition(), eye)
            self.burst = self.burst - 1
            self.burstTimer = BURST_GAP
            if self.burst == 0 then
                self.cooldown = 2.8 + math.random() * 1.8
            end
        end
    elseif self.windup > 0 then
        self.windup = self.windup - dt
        if self.windup <= 0 then
            if canSee(self, p, eye) then
                self.burst = BURST
                self.burstTimer = 0.0
            else
                self.cooldown, self.retarget = 0.65, 0
            end
        end
    elseif self.cooldown <= 0 and alive and self.state == "hunt" then
        local visible, distance = canSee(self, p, eye)
        if visible and distance < 32 then
            self.windup = WINDUP
            PlaySound("Sounds/drone_alert.wav", { volume = 0.7, position = p })
        else
            self.cooldown = 0.5
        end
    end

    self.flash = approach(self.flash, 0.0, 8.0, dt)
    local glow = self.windup > 0 and (1.0 - self.windup / WINDUP) or 0.0
    self:SetLightIntensity(EYE + glow * 18.0 + self.flash * 25.0)
end
