-- The player: a capsule that runs, walks and jumps, and the camera on top of it.
--
-- The capsule's rotation is locked; the camera child carries both the look
-- yaw and pitch. Movement sets the horizontal velocity toward what the keys ask
-- for and leaves the vertical one to gravity, so walls and slopes are the
-- physics engine's business. As in a tactical shooter, the default pace is a
-- run, and Shift walks: slower, quiet, and steadier to shoot from.
-- Game.lua switches the player on and off and sets the mouse sensitivity.
--
-- Movement runs on the simulation's ticks (OnUpdate); the look runs every
-- rendered frame (OnFrame), straight from the mouse, so turning is as smooth
-- as the frame rate and never waits for a tick.

local KEY_W, KEY_A, KEY_S, KEY_D = 87, 65, 83, 68
local KEY_SPACE, KEY_SHIFT = 32, 340

local RUN_SPEED = 6.4
local WALK_SPEED = 2.9
local JUMP_SPEED = 4.7
local GROUND_ACCEL = 54.0 -- metres per second squared
local AIR_ACCEL = 12.0
-- Mouse sensitivity in Counter-Strike's units, 0.022 degrees of turn per
-- count times the setting, so a player's number carries over (a Valorant
-- setting is the same turn at 3.18 times less).
local DEGREES_PER_COUNT = 0.022
local EYE_HEIGHT = 0.72 -- camera above the capsule's centre
local FEET = 0.9 -- capsule's centre to the soles
local STRIDE = 2.6 -- metres between footsteps at a run
local MAX_HEALTH = 100
local REGEN_DELAY = 5.0
local REGEN_RATE = 6.0 -- health a second, once REGEN_DELAY has passed without a hit

local function clamp(x, lo, hi) return math.max(lo, math.min(hi, x)) end

local function approach(current, target, rate, dt)
    return target + (current - target) * math.exp(-rate * dt)
end

function OnCreate(self)
    self.camera = Find("Camera")
    self.start = self:GetPosition()
    self.yaw, self.pitch = 0.0, 0.0
    self.kick, self.kickYaw = 0.0, 0.0
    self.lookScale = 1.0
    self.sensitivity = 1.0 -- Game.lua sets it from the card's slider before play starts
    self.active = false
    self.health = MAX_HEALTH
    self.sinceHit = 0.0
    self.stride, self.bob, self.bobAmount = 0.0, 0.0, 0.0
    self.grounded, self.fallSpeed = true, 0.0
    self.jumpHeld = false
    self.jumpBuffer, self.grace = 0, 0
    self.step = 0
    self.deathTilt = 0.0
end

-- Game.lua: input on or off (title card, pause, death).
function SetActive(self, active)
    self.active = active
    self.jumpHeld = Input.IsKeyPressed(KEY_SPACE)
    self.jumpBuffer = 0
end

function Respawn(self)
    self:SetPosition(self.start.x, self.start.y, self.start.z)
    self:SetLinearVelocity(0, 0, 0)
    self.yaw, self.pitch, self.kick, self.kickYaw = 0.0, 0.0, 0.0, 0.0
    self.health = MAX_HEALTH
    self.stride, self.bob, self.bobAmount, self.fallSpeed = 0, 0, 0, 0
    self.grace, self.lookScale = 0, 1
    self.sinceHit = REGEN_DELAY
    self.deathTilt = 0.0
    Find("Game"):Call("PlayerHealth", self.health, MAX_HEALTH)
end

-- Weapon.lua: recoil throws the view up (and a little sideways), then it settles.
function Kick(self, up, side)
    self.kick = self.kick + up
    self.kickYaw = self.kickYaw + side
end

-- Game.lua: the setting on the pause card.
function SetSensitivity(self, sensitivity)
    self.sensitivity = sensitivity
end

-- Weapon.lua: aiming down sights slows the look so the target does not jump.
function SetLookScale(self, scale)
    self.lookScale = scale
end

function GetSpeed(self)
    local v = self:GetLinearVelocity()
    return math.sqrt(v.x * v.x + v.z * v.z), self.grounded
end

function IsAlive(self)
    return self.health > 0
end

-- Drone bolts: where the hit came from tilts the view away from it.
function TakeDamage(self, amount, fromX, fromZ)
    if self.health <= 0 then
        return
    end
    self.health = math.max(0, self.health - amount)
    self.sinceHit = 0.0
    self.kick = self.kick + 0.025
    if fromX then
        local p = self:GetPosition()
        local side = (fromX - p.x) * math.cos(self.yaw) - (fromZ - p.z) * math.sin(self.yaw)
        self.kickYaw = self.kickYaw + (side > 0 and -0.03 or 0.03)
    end
    PlaySound("Sounds/hurt.wav", { volume = 0.9, pitch = 0.95 + math.random() * 0.1 })
    local game = Find("Game")
    game:Call("PlayerHealth", self.health, MAX_HEALTH)
    if self.health <= 0 then
        self.active = false
        game:Call("PlayerDied")
    end
end

local function moveInput()
    local forward, right = 0, 0
    if Input.IsKeyPressed(KEY_W) then forward = forward + 1 end
    if Input.IsKeyPressed(KEY_S) then forward = forward - 1 end
    if Input.IsKeyPressed(KEY_D) then right = right + 1 end
    if Input.IsKeyPressed(KEY_A) then right = right - 1 end
    return forward, right
end

local function footstep(self, volume)
    self.step = self.step % 4 + 1
    PlaySound("Sounds/footstep_" .. self.step .. ".wav", { volume = volume, pitch = 0.92 + math.random() * 0.16 })
end

function OnUpdate(self, dt)
    if dt <= 0 then
        return
    end
    local p = self:GetPosition()
    local v = self:GetLinearVelocity()

    local distance = RaycastWorld(Vec3(p.x, p.y, p.z), Vec3(0, -1, 0), FEET + 0.4, self)
    local grounded = distance ~= nil and distance < FEET + 0.08 and v.y < 0.5
    if grounded and not self.grounded and self.fallSpeed < -4.0 then
        PlaySound("Sounds/land.wav", { volume = math.min(1.0, -self.fallSpeed / 9.0) })
    end
    self.grounded = grounded
    self.fallSpeed = v.y

    local tx, tz, walking = 0.0, 0.0, false
    if self.active then
        local forward, right = moveInput()
        local length = math.sqrt(forward * forward + right * right)
        if length > 0 then
            walking = Input.IsKeyPressed(KEY_SHIFT)
            local speed = (walking and WALK_SPEED or RUN_SPEED) / length
            local s, c = math.sin(self.yaw), math.cos(self.yaw)
            -- The camera looks along -Z turned by yaw: forward (-sin, -cos), right (cos, -sin).
            tx = (-s * forward + c * right) * speed
            tz = (-c * forward - s * right) * speed
        end

        local jump = Input.IsKeyPressed(KEY_SPACE)
        -- A press just before landing or just after leaving an edge should count,
        -- but the ray still reaching the floor on ascent must not grant a second jump.
        self.jumpBuffer = jump and not self.jumpHeld and 0.1 or self.jumpBuffer - dt
        self.grace = grounded and 0.075 or self.grace - dt
        if self.jumpBuffer > 0 and self.grace > 0 then
            self.jumpBuffer, self.grace = 0, 0
            v.y = JUMP_SPEED
            PlaySound("Sounds/jump.wav", { volume = 0.6 })
        end
        self.jumpHeld = jump
    end

    -- Limit acceleration along the wish vector, not each axis independently.
    -- Letting go in mid-air carries momentum; opposite input brakes hard on land.
    local dx, dz = tx - v.x, tz - v.z
    local change = math.sqrt(dx * dx + dz * dz)
    if change > 0 and (grounded or tx ~= 0 or tz ~= 0) then
        local accel = grounded and GROUND_ACCEL or AIR_ACCEL
        if grounded and tx * v.x + tz * v.z <= 0 then accel = 82 end
        local factor = math.min(1, accel * dt / change)
        self:SetLinearVelocity(v.x + dx * factor, v.y, v.z + dz * factor)
    elseif v.y ~= self.fallSpeed then
        self:SetLinearVelocity(v.x, v.y, v.z)
    end

    -- Footsteps by distance walked, so a sprint steps faster than a walk.
    local speed = math.sqrt(v.x * v.x + v.z * v.z)
    if grounded and speed > 0.5 then
        self.stride = self.stride + speed * dt
        if self.stride >= STRIDE then
            self.stride = self.stride - STRIDE
            -- Walking is near silent: the point of walking.
            footstep(self, walking and 0.08 or 0.45)
        end
        self.bob = self.bob + speed * dt * (math.pi / STRIDE)
    else
        self.bob = approach(self.bob, math.floor(self.bob / math.pi + 0.5) * math.pi, 6.0, dt)
    end

    if self.active then
        self.sinceHit = self.sinceHit + dt
        if self.sinceHit > REGEN_DELAY and self.health < MAX_HEALTH then
            self.health = math.min(MAX_HEALTH, self.health + REGEN_RATE * dt)
            Find("Game"):Call("PlayerHealth", self.health, MAX_HEALTH)
        end
    end
    self.bobAmount = grounded and math.min(1.0, speed / RUN_SPEED) or 0.0
end

function OnFrame(self, dt)
    if self.active and Input.IsCursorLocked() then
        local dx, dy = Input.GetMouseDelta()
        local turn = math.rad(DEGREES_PER_COUNT * self.sensitivity) * self.lookScale
        self.yaw = self.yaw - dx * turn
        self.pitch = clamp(self.pitch - dy * turn, -1.5, 1.5)
    end
    if self.health <= 0 then
        self.deathTilt = approach(self.deathTilt, 1.0, 2.5, dt)
    end

    self.kick = approach(self.kick, 0.0, 9.0, dt)
    self.kickYaw = approach(self.kickYaw, 0.0, 9.0, dt)
    local bobY = (1 - math.cos(self.bob * 2)) * 0.006 * self.bobAmount
    local bobRoll = math.sin(self.bob) * 0.0015 * self.bobAmount
    -- Dead: the view sinks to the ground and rolls over.
    self.camera:SetPosition(0, EYE_HEIGHT + bobY - self.deathTilt * 1.2, 0)
    self.camera:SetRotation(self.pitch + self.kick - self.deathTilt * 0.4, self.yaw + self.kickYaw,
        bobRoll + self.deathTilt * 0.9)
end
