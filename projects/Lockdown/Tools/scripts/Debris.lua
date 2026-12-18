-- A piece of a destroyed drone, thrown out of the explosion and cleared away later.

local LIFETIME = 7.0

function OnCreate(self)
    self.life = LIFETIME
end

-- Drone.lua: carried along with the drone's own velocity, plus the blast.
function Throw(self, vx, vy, vz)
    local angle = math.random() * math.pi * 2
    local out = 3.0 + math.random() * 4.0
    self:SetLinearVelocity(vx + math.cos(angle) * out, vy + 2.5 + math.random() * 4.0, vz + math.sin(angle) * out)
    self:SetAngularVelocity((math.random() - 0.5) * 20, (math.random() - 0.5) * 20, (math.random() - 0.5) * 20)
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
    end
end
