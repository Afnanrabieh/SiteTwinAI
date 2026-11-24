import { useMemo } from 'react'
import { Grid } from '@react-three/drei'
import type { ThreeElements } from '@react-three/fiber'
import * as THREE from 'three'

type SceneProps = ThreeElements['group'] & {
  showHeatmap: boolean
  showDesign: boolean
  showScan: boolean
}

function Floor({ y }: { y: number }) {
  return (
    <mesh position={[0, y, 0]}>
      <boxGeometry args={[5, 0.12, 4]} />
      <meshStandardMaterial color="#b4b1a8" transparent opacity={0.76} roughness={0.85} />
    </mesh>
  )
}

function ScanCloud({ heatmap }: { heatmap: boolean }) {
  const geometry = useMemo(() => {
    const positions: number[] = []
    const colors: number[] = []
    const color = new THREE.Color()
    for (let floor = 0; floor < 4; floor += 1) {
      for (let index = 0; index < 620; index += 1) {
        const x = (Math.sin(index * 17.13 + floor * 3.1) * 2.45)
        const z = (Math.cos(index * 7.31 + floor * 4.7) * 1.95)
        const y = floor * 1.18 + ((index * 37) % 100) / 100 * 1.05
        positions.push(x, y, z)
        const offset = Math.abs(Math.sin(index * 0.16 + floor * 1.2))
        color.set(heatmap ? (offset > 0.87 ? '#d76746' : offset > 0.68 ? '#e2a35d' : '#829b8f') : '#9da39e')
        colors.push(color.r, color.g, color.b)
      }
    }
    const result = new THREE.BufferGeometry()
    result.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
    result.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
    return result
  }, [heatmap])

  return (
    <points geometry={geometry}>
      <pointsMaterial size={0.027} vertexColors transparent opacity={0.95} sizeAttenuation />
    </points>
  )
}

function Frame({ showDesign }: { showDesign: boolean }) {
  const columns = [-2.4, 0, 2.4].flatMap((x) =>
    [-1.8, 1.8].map((z) => [x, z] as const),
  )
  return (
    <group>
      {[0, 1, 2, 3].map((level) => <Floor key={level} y={level * 1.18} />)}
      {columns.map(([x, z], index) => (
        <mesh key={index} position={[x, 1.8, z]}>
          <boxGeometry args={[0.14, 3.65, 0.14]} />
          <meshStandardMaterial color="#e7e2d7" wireframe={!showDesign} transparent opacity={showDesign ? 0.92 : 0.35} />
        </mesh>
      ))}
      <mesh position={[0, 2.25, 0]}>
        <boxGeometry args={[1.15, 4.4, 0.16]} />
        <meshStandardMaterial color="#d3cdc1" wireframe={!showDesign} transparent opacity={showDesign ? 0.75 : 0.25} />
      </mesh>
    </group>
  )
}

export default function ViewerScene({ showHeatmap, showDesign, showScan, ...groupProps }: SceneProps) {
  return (
    <group {...groupProps}>
      <ambientLight intensity={1.3} />
      <directionalLight position={[5, 8, 6]} intensity={2} />
      <Grid args={[20, 20]} position={[0, -0.08, 0]} cellColor="#343a37" sectionColor="#505750" fadeDistance={16} />
      {showDesign && <Frame showDesign />}
      {showScan && <ScanCloud heatmap={showHeatmap} />}
    </group>
  )
}
