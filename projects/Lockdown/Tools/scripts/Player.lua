-- The player: a capsule that walks, sprints and jumps, and the camera on top of it.
--
-- The capsule's rotation is locked; the camera child carries both the look
-- yaw and pitch. Movement sets the horizontal velocity toward what the keys ask
-- for and leaves the vertical one to gravity, so walls and slopes are the
-- physics engine's business. Game.lua switches the player on and off.

local KEY_W, KEY_A, KEY_S, KEY_D = 87, 65, 83, 68
local KEY_SPACE, KEY_SHIFT = 32, 340

local WALK_SPEED = 4.3
local SPRINT_SPEED = 7.2
local JUMP_SPEED = 5.0
local GROUND_ACCEL = 14.0
local AIR_ACCEL = 2.5
local LOOK_SENSITIVITY = 0.0022 -- radians per pixel of mouse travel
local EYE_HEIGHT = 0.72 -- camera above the capsule's centre
local FEET = 0.9 -- capsule's centre to the soles
local STRIDE = 2.1 -- metres between footsteps at a walk
local MAX_HEALTH = 100
local REGEN_DELAY = 5.0
local REGEN_RATE = 6.0 -- health a second, once REGEN_DELAY has passed without a hit

local function clamp(x, lo, hi) return math.max(lo, math.min(hi, x)) end

local function approach(current, target, rate, dt)
    return current + (target - current) * math.min(1.0, rate * dt)
end

function OnCreate(self)
    self.camera = Find("Camera")
    self.start = self:GetPosition()
    self.yaw, self.pitch = 0.0, 0.0
    self.kick, self.kickYaw = 0.0, 0.0
    self.lookScale = 1.0
    self.active = false
    self.health = MAX_HEALTH
    self.sinceHit = 0.0
    self.stride, self.bob = 0.0, 0.0
    self.grounded, self.fallSpeed = true, 0.0
    self.jumpHeld = false
    self.step = 0
    self.deathTilt = 0.0
end

-- Game.lua: input on or off (title card, pause, death).
function SetActive(self, active)
    self.active = active
end

function Respawn(self)
    self:SetPosition(self.start.x, self.start.y, self.start.z)
    self:SetLinearVelocity(0, 0, 0)
    self.yaw, self.pitch, self.kick, self.kickYaw = 0.0, 0.0, 0.0, 0.0
    self.health = MAX_HEALTH
    self.sinceHit = REGEN_DELAY
    self.deathTilt = 0.0
    Find("Game"):Call("PlayerHealth", self.health, MAX_HEALTH)
end

-- Weapon.lua: recoil throws the view up (and a little sideways), then it settles.
function Kick(self, up, side)
    self.kick = self.kick + up
    self.kickYaw = self.kickYaw + side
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
    local grounded = distance ~= nil and distance < FEET + 0.12
    if grounded and not self.grounded and self.fallSpeed < -4.0 then
        PlaySound("Sounds/land.wav", { volume = math.min(1.0, -self.fallSpeed / 9.0) })
    end
    self.grounded = grounded
    self.fallSpeed = v.y

    local tx, tz, sprinting = 0.0, 0.0, false
    if self.active then
        local dx, dy = Input.GetMouseDelta()
        if Input.IsCursorLocked() then
            self.yaw = self.yaw - dx * LOOK_SENSITIVITY * self.lookScale
            self.pitch = clamp(self.pitch - dy * LOOK_SENSITIVITY * self.lookScale, -1.5, 1.5)
        end

        local forward, right = moveInput()
        local length = math.sqrt(forward * forward + right * right)
        if length > 0 then
            sprinting = forward > 0 and Input.IsKeyPressed(KEY_SHIFT)
            local speed = (sprinting and SPRINT_SPEED or WALK_SPEED) / length
            local s, c = math.sin(self.yaw), math.cos(self.yaw)
            -- The camera looks along -Z turned by yaw: forward (-sin, -cos), right (cos, -sin).
            tx = (-s * forward + c * right) * speed
            tz = (-c * forward - s * right) * speed
        end

        local jump = Input.IsKeyPressed(KEY_SPACE)
        if jump and not self.jumpHeld and grounded then
            v.y = JUMP_SPEED
            PlaySound("Sounds/jump.wav", { volume = 0.6 })
        end
        self.jumpHeld = jump
    end

    local accel = grounded and GROUND_ACCEL or AIR_ACCEL
    self:SetLinearVelocity(approach(v.x, tx, accel, dt), v.y, approach(v.z, tz, accel, dt))

    -- Footsteps by distance walked, so a sprint steps faster than a walk.
    local speed = math.sqrt(v.x * v.x + v.z * v.z)
    if grounded and speed > 0.5 then
        self.stride = self.stride + speed * dt
        local stride = sprinting and STRIDE * 1.25 or STRIDE
        if self.stride >= stride then
            self.stride = self.stride - stride
            footstep(self, sprinting and 0.55 or 0.4)
        end
        self.bob = self.bob + speed * dt * (math.pi / STRIDE)
    else
        self.bob = approach(self.bob, math.floor(self.bob / math.pi + 0.5) * math.pi, 6.0, dt)
    end

    if self.health > 0 then
        self.sinceHit = self.sinceHit + dt
        if self.sinceHit > REGEN_DELAY and self.health < MAX_HEALTH then
            self.health = math.min(MAX_HEALTH, self.health + REGEN_RATE * dt)
            Find("Game"):Call("PlayerHealth", self.health, MAX_HEALTH)
        end
    else
        self.deathTilt = approach(self.deathTilt, 1.0, 2.5, dt)
    end

    self.kick = approach(self.kick, 0.0, 9.0, dt)
    self.kickYaw = approach(self.kickYaw, 0.0, 9.0, dt)
    local bobAmount = grounded and math.min(1.0, speed / WALK_SPEED) or 0.0
    local bobY = math.abs(math.sin(self.bob)) * 0.045 * bobAmount
    local bobRoll = math.sin(self.bob) * 0.006 * bobAmount
    -- Dead: the view sinks to the ground and rolls over.
    self.camera:SetPosition(0, EYE_HEIGHT + bobY - self.deathTilt * 1.2, 0)
    self.camera:SetRotation(self.pitch + self.kick - self.deathTilt * 0.4, self.yaw + self.kickYaw,
        bobRoll + self.deathTilt * 0.9)
end
