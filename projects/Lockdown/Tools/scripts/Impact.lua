-- A bullet hole: stays a while, then goes, so a long fight does not fill the yard with them.

local LIFETIME = 15.0

function OnCreate(self)
    self.life = LIFETIME
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
    end
end
