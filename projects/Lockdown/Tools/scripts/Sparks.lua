-- Sparks where a round hit: a flash of light and streaks, gone in a few frames.

local LIFETIME = 0.07

function OnCreate(self)
    self.life = LIFETIME
    self.intensity = self:GetLightIntensity() or 0
    local s = 0.7 + math.random() * 0.6
    self:SetScale(s, s, s)
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
        return
    end
    self:SetLightIntensity(self.intensity * self.life / LIFETIME)
end
