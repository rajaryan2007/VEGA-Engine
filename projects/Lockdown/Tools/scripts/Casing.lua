-- A spent casing: thrown out of the ejection port by Weapon.lua, it tinkles on its
-- first bounce and is cleared away a few seconds later.

local LIFETIME = 4.0

function OnCreate(self)
    self.life = LIFETIME
    self.landed = false
end

function OnCollisionEnter(self, other, contact)
    if self.landed or other:GetName() == "Player" then
        return
    end
    self.landed = true
    PlaySound("Sounds/casing_" .. math.random(1, 3) .. ".wav",
        { volume = 0.35, pitch = 0.9 + math.random() * 0.2, position = contact.point })
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
    end
end
