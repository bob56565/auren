import Phaser from 'phaser'

export default class WorldScene extends Phaser.Scene {
  constructor() {
    super('WorldScene')
    this.devices = {}
    this.connected = false
    this.currentContext = {
      location: 'Living Room',
      time_of_day: 'Night',
      call_state: 'NotRinging'
    }
  }

  preload() {
    // No external assets - drawing everything with graphics
  }

  create() {
    this.createRooms()
    this.createDevices()
    this.createHUD()
    this.connectWebSocket()
    
    // Context controls
    this.createContextPanel()
    
    // Start polling for EEG data
    this.time.addEvent({
      delay: 500,
      callback: this.pollEEG,
      callbackScope: this,
      loop: true
    })
  }

  createRooms() {
    const graphics = this.add.graphics()
    
    // Living Room (top left)
    graphics.lineStyle(2, 0x2a2a3a)
    graphics.fillStyle(0x151520)
    graphics.fillRect(50, 50, 400, 250)
    graphics.strokeRect(50, 50, 400, 250)
    this.add.text(80, 70, 'LIVING ROOM', { fontSize: '16px', color: '#00ff88' })
    
    // Kitchen (top right)
    graphics.fillStyle(0x151520)
    graphics.fillRect(470, 50, 300, 250)
    graphics.strokeRect(470, 50, 300, 250)
    this.add.text(500, 70, 'KITCHEN', { fontSize: '16px', color: '#00ff88' })
    
    // Bedroom (bottom left)
    graphics.fillStyle(0x151520)
    graphics.fillRect(50, 320, 350, 200)
    graphics.strokeRect(50, 320, 350, 200)
    this.add.text(80, 340, 'BEDROOM', { fontSize: '16px', color: '#00ff88' })
    
    // Garage (bottom middle)
    graphics.fillStyle(0x151520)
    graphics.fillRect(420, 320, 350, 200)
    graphics.strokeRect(420, 320, 350, 200)
    this.add.text(450, 340, 'GARAGE', { fontSize: '16px', color: '#00ff88' })
  }

  createDevices() {
    // Living Room Lights
    this.devices.living_lights = this.add.circle(200, 150, 20, 0xffffaa, 0.3)
    this.devices.lights_label = this.add.text(170, 180, 'LIGHTS: OFF', { 
      fontSize: '12px', color: '#888' 
    })
    
    // Curtains
    this.devices.curtains = this.add.rectangle(380, 120, 40, 80, 0x8888ff, 0.8)
    this.devices.curtains_label = this.add.text(340, 200, 'CURTAINS: OPEN', { 
      fontSize: '12px', color: '#888' 
    })
    
    // Thermostat
    this.devices.thermostat = this.add.circle(320, 100, 15, 0x00ccff)
    this.devices.thermostat_label = this.add.text(280, 80, '72°F', { 
      fontSize: '12px', color: '#00ccff' 
    })
    
    // TV
    this.devices.tv = this.add.rectangle(120, 130, 60, 40, 0x333333)
    this.devices.tv_active = this.add.rectangle(120, 130, 56, 36, 0x00ff88, 0)
    this.devices.tv_label = this.add.text(100, 180, 'TV: OFF', { 
      fontSize: '12px', color: '#888' 
    })
    
    // Car in Garage
    this.devices.car = this.add.rectangle(600, 400, 100, 60, 0x666666)
    this.devices.car_engine = this.add.circle(600, 400, 30, 0x00ff00, 0)
    this.devices.car_label = this.add.text(560, 450, 'CAR: STOPPED', { 
      fontSize: '12px', color: '#888' 
    })
    
    // Phone
    this.devices.phone = this.add.rectangle(200, 400, 30, 50, 0x444444)
    this.devices.phone_ring = this.add.circle(200, 370, 8, 0xff0000, 0)
    this.devices.phone_label = this.add.text(170, 460, 'PHONE: IDLE', { 
      fontSize: '12px', color: '#888' 
    })
  }

  createHUD() {
    // EEG State Panel
    this.hud_bg = this.add.rectangle(850, 350, 280, 680, 0x151520).setOrigin(0.5)
    
    this.add.text(730, 30, 'BRAIN HUD', { 
      fontSize: '18px', color: '#00ff88', fontStyle: 'bold' 
    })
    
    this.eeg_state_text = this.add.text(730, 70, 'State: NEUTRAL', { 
      fontSize: '14px', color: '#fff' 
    })
    
    this.confidence_text = this.add.text(730, 100, 'Confidence: 0%', { 
      fontSize: '14px', color: '#888' 
    })
    
    this.armed_text = this.add.text(730, 130, 'Armed: NO', { 
      fontSize: '14px', color: '#ff4444' 
    })
    
    this.signal_quality_text = this.add.text(730, 160, 'Signal: Good', { 
      fontSize: '14px', color: '#00ff88' 
    })
    
    // Recent commands
    this.add.text(730, 200, 'Last Commands:', { 
      fontSize: '14px', color: '#888' 
    })
    this.command_log = []
    for (let i = 0; i < 5; i++) {
      this.command_log.push(
        this.add.text(730, 230 + i * 25, '-', { fontSize: '12px', color: '#666' })
      )
    }
  }

  createContextPanel() {
    // Context panel
    this.add.text(50, 540, 'CONTEXT:', { fontSize: '14px', color: '#00ff88' })
    
    this.context_text = this.add.text(50, 570, 
      `Location: ${this.currentContext.location}\n` +
      `Time: ${this.currentContext.time_of_day}\n` +
      `Call: ${this.currentContext.call_state}`,
      { fontSize: '12px', color: '#ccc', lineSpacing: 5 }
    )
    
    // Control buttons for context
    const locations = ['Living Room', 'Car', 'Bedroom']
    locations.forEach((loc, i) => {
      const btn = this.add.rectangle(150 + i * 120, 650, 100, 30, 0x2a2a3a)
        .setInteractive()
      this.add.text(150 + i * 120, 650, loc, { fontSize: '11px', color: '#fff' })
        .setOrigin(0.5)
      btn.on('pointerdown', () => this.changeLocation(loc))
    })
    
    // Arm button
    this.arm_btn = this.add.rectangle(850, 450, 100, 40, 0x00ff88)
      .setInteractive()
    this.arm_text = this.add.text(850, 450, 'ARM', { 
      fontSize: '16px', color: '#0a0a0f', fontStyle: 'bold' 
    }).setOrigin(0.5)
    this.arm_btn.on('pointerdown', () => this.armSystem())
  }

  connectWebSocket() {
    try {
      this.ws = new WebSocket('ws://localhost:8001/ws')
      this.ws.onopen = () => {
        this.connected = true
        this.addEvent('Connected to AUREN Core')
      }
      this.ws.onmessage = (event) => {
        const data = JSON.parse(event.data)
        this.handleCommand(data)
      }
    } catch (e) {
      console.log('WS connection failed, will poll instead')
    }
  }

  async pollEEG() {
    // Poll for commands from backend
    try {
      const resp = await fetch('http://localhost:8001/api/v1/health')
      if (!resp.ok) return
      const data = await resp.json()
      
      this.eeg_state_text.setText(`State: ${data.auren_state}`)
      
      if (data.armed) {
        this.armed_text.setText('Armed: YES')
        this.armed_text.setColor('#00ff88')
      } else {
        this.armed_text.setText('Armed: NO')
        this.armed_text.setColor('#ff4444')
      }
    } catch (e) {
      // Backend not ready
    }
  }

  handleCommand(data) {
    if (data.command) {
      this.executeCommand(data.command)
    }
  }

  executeCommand(command) {
    const timestamp = new Date().toLocaleTimeString()
    
    switch (command) {
      case 'CMD_LIVING_LIGHTS_ON':
        this.devices.living_lights.setAlpha(1)
        this.devices.lights_label.setText('LIGHTS: ON')
        this.devices.lights_label.setColor('#00ff88')
        this.addEvent(`${timestamp}: Lights ON`)
        break
        
      case 'CMD_CAR_START_ENGINE':
        this.devices.car_engine.setAlpha(1)
        this.devices.car_label.setText('CAR: STARTED')
        this.devices.car_label.setColor('#00ff88')
        this.addEvent(`${timestamp}: Car STARTED`)
        break
        
      case 'CMD_PHONE_ANSWER':
        this.devices.phone_ring.setAlpha(0)
        this.devices.phone_label.setText('PHONE: ANSWERED')
        this.devices.phone_label.setColor('#00ff88')
        this.addEvent(`${timestamp}: Call ANSWERED`)
        break
    }
  }

  armSystem() {
    fetch('http://localhost:8001/api/v1/arm', { method: 'POST' })
      .then(() => this.addEvent('System ARMED'))
  }

  changeLocation(loc) {
    this.currentContext.location = loc
    this.context_text.setText(
      `Location: ${this.currentContext.location}\n` +
      `Time: ${this.currentContext.time_of_day}\n` +
      `Call: ${this.currentContext.call_state}`
    )
    
    // Update backend context
    fetch('http://localhost:8001/api/v1/context', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ location: loc })
    })
  }

  addEvent(message) {
    // Shift log up
    for (let i = this.command_log.length - 1; i > 0; i--) {
      this.command_log[i].setText(this.command_log[i-1].text)
      this.command_log[i].setColor(this.command_log[i-1].style.color)
    }
    this.command_log[0].setText(message)
    this.command_log[0].setColor('#00ff88')
  }
}
