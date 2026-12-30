-- Emissive streaks, without adding a light to every pixel of the yard.

local LIFETIME = 0.07

function OnCreate(self)
    self.life = LIFETIME
    self.size = 0.7 + math.random() * 0.6
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
        return
    end
    local s = self.size * self.life / LIFETIME
    self:SetScale(s, s, s)
end
