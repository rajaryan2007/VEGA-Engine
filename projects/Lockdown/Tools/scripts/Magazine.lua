-- An empty magazine dropped on a reload: it clatters on the ground and is cleared away later.

local LIFETIME = 8.0

function OnCreate(self)
    self.life = LIFETIME
    self.landed = false
end

function OnCollisionEnter(self, other, contact)
    if self.landed or other:GetName() == "Player" then
        return
    end
    self.landed = true
    PlaySound("Sounds/mag_drop.wav", { volume = 0.5, pitch = 0.95 + math.random() * 0.1, position = contact.point })
end

function OnUpdate(self, dt)
    self.life = self.life - dt
    if self.life <= 0 then
        self:Destroy()
    end
end
