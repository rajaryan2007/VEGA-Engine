-- A drone's rotor: spins, opposite pairs the opposite way, as a quadcopter's do.

local SPEED = 75.0 -- radians a second

function OnCreate(self)
    local index = tonumber(string.match(self:GetName(), "%d+")) or 1
    self.direction = index % 2 == 0 and -1 or 1
    self.angle = math.random() * math.pi
end

function OnUpdate(self, dt)
    self.angle = (self.angle + SPEED * self.direction * dt) % (2 * math.pi)
    self:SetRotation(0, self.angle, 0)
end
