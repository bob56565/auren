import Phaser from 'phaser'
import WorldScene from './scenes/WorldScene.js'

const config = {
  type: Phaser.AUTO,
  width: 1000,
  height: 700,
  parent: 'game-container',
  backgroundColor: '#0a0a0f',
  scene: WorldScene
}

const game = new Phaser.Game(config)
