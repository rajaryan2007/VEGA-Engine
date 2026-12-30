-- A drone blowing up: a fireball that swells and a flash that lights the yard, then gone.

local DURATION = 0.45

function OnCreate(self)
    self.t = 0.0
    self.intensity = self:GetLightIntensity() or 0
    self:SetRotation(math.random() * 6.28, math.random() * 6.28, 0)
end

function OnUpdate(self, dt)
    self.t = self.t + dt
    local k = self.t / DURATION
    if k >= 1.0 then
        self:Destroy()
        return
    end
    -- Fast out, then slowing, and shrinking away over the last third.
    local s = 0.4 + 2.2 * math.sqrt(k)
    if k > 0.66 then
        s = s * (1.0 - (k - 0.66) / 0.34)
    end
    self:SetScale(s, s, s)
    self:SetLightIntensity(self.intensity * (1.0 - k) * (1.0 - k))
end
