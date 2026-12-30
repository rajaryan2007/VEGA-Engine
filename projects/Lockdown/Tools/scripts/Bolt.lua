-- A drone's bolt: a glowing slug that flies straight until it hits something.
--
-- It is not a rigid body: each frame it casts a ray over the distance it is
-- about to travel, so a fast bolt cannot pass through a thin wall or the player.

local LIFETIME = 3.0

function OnCreate(self)
    self.life = LIFETIME
    self.game = Find("Game")
    self.run = self.game:Call("RunNumber")
end

-- Drone.lua: a unit direction, a speed in m/s and the damage it does.
function Launch(self, dx, dy, dz, speed, damage)
    self.dir = Vec3(dx, dy, dz)
    self.speed = speed
    self.damage = damage
    -- The model is long along +Z: pitch it, then turn it, onto the direction.
    self:SetRotation(-math.asin(math.max(-1, math.min(1, dy))), math.atan(dx, dz), 0)
end

function OnUpdate(self, dt)
    if self.run ~= self.game:Call("RunNumber") then
        self:Destroy()
        return
    end
    if not self.dir or dt <= 0 or self.game:Call("IsPaused") then
        return
    end
    local p = self:GetPosition()
    local step = self.speed * dt
    local _, hit, point = RaycastWorld(p, self.dir, step)
    if hit then
        if hit:GetName() == "Player" then
            hit:Call("TakeDamage", self.damage, p.x, p.z)
        else
            PlaySound("Sounds/impact_metal_" .. math.random(1, 3) .. ".wav",
                { volume = 0.35, pitch = 1.3 + math.random() * 0.2, position = point })
        end
        self:Destroy()
        return
    end
    self:SetPosition(p.x + self.dir.x * step, p.y + self.dir.y * step, p.z + self.dir.z * step)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
    end
end
