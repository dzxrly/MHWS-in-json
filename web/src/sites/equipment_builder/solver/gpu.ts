// The project's DOM typings predate WebGPU. Keep its optional API local to
// the worker, with no ambient changes to the rest of the site.
interface Buffer {
  mapAsync(mode: number): Promise<void>;
  getMappedRange(): ArrayBuffer;
  unmap(): void;
}
interface Device {
  createBuffer(options: { size: number; usage: number }): Buffer;
  createShaderModule(options: { code: string }): unknown;
  createComputePipelineAsync(options: object): Promise<{ getBindGroupLayout(i: number): unknown }>;
  createBindGroup(options: object): unknown;
  createCommandEncoder(): {
    beginComputePass(): {
      setPipeline(pipeline: unknown): void;
      setBindGroup(index: number, group: unknown): void;
      dispatchWorkgroups(count: number): void;
      end(): void;
    };
    copyBufferToBuffer(src: Buffer, offset: number, dst: Buffer, dest: number, size: number): void;
    finish(): unknown;
  };
  queue: { writeBuffer(buffer: Buffer, offset: number, data: Int32Array): void; submit(commands: unknown[]): void };
  destroy(): void;
}
interface Adapter {
  requestDevice(): Promise<Device>;
}

// One invocation per (charm, first part, second part). Each demand has
// already had the *best possible* contribution of the other parts deducted.
const code = `
@group(0) @binding(0) var<storage, read> rows: array<i32>;
@group(0) @binding(1) var<storage, read_write> reject: array<u32>;
@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) id: vec3u) {
  let i = id.x;
  if (i >= arrayLength(&reject)) { return; }
  let width = u32(rows[0]);
  let a = u32(rows[1]);
  let b = u32(rows[2]);
  let first = 3u + (i / b % a) * width;
  let second = 3u + (a + i % b) * width;
  let goal = 3u + (a + b + i / (a * b)) * width;
  for (var k = 0u; k < width; k++) {
    if (rows[first + k] + rows[second + k] < rows[goal + k]) {
      reject[i] = 1u;
      return;
    }
  }
  reject[i] = 0u;
}`;

export async function gpuFilter(demand: number[][], first: number[][], second: number[][]) {
  const count = demand.length * first.length * second.length;
  // Bound readback to 16 MiB and stay within a single portable dispatch.
  if (!demand[0].length || count > 65535 * 64) return null;
  let device: Device | undefined;
  try {
    const { gpu } = navigator as Navigator & { gpu?: { requestAdapter(): Promise<Adapter | null> } };
    const adapter = await gpu?.requestAdapter();
    if (!adapter) return null;
    const rows = [demand[0].length, first.length, second.length, ...first.flat(), ...second.flat(), ...demand.flat()];
    if (rows.some(n => !Number.isInteger(n) || Math.abs(n) >= 2 ** 30)) return null;
    device = await adapter.requestDevice();
    const pipeline = await device.createComputePipelineAsync({
      layout: "auto", compute: { module: device.createShaderModule({ code }), entryPoint: "main" },
    });
    const size = count * 4;
    const storage = 128, copySrc = 4, copyDst = 8, mapRead = 1;
    const input = device.createBuffer({ size: rows.length * 4, usage: storage | copyDst });
    const output = device.createBuffer({ size, usage: storage | copySrc });
    const readback = device.createBuffer({ size, usage: mapRead | copyDst });
    device.queue.writeBuffer(input, 0, new Int32Array(rows));
    const bind = device.createBindGroup({
      layout: pipeline.getBindGroupLayout(0),
      entries: [input, output].map((buffer, binding) => ({ binding, resource: { buffer } })),
    });
    const encoder = device.createCommandEncoder();
    const pass = encoder.beginComputePass();
    pass.setPipeline(pipeline);
    pass.setBindGroup(0, bind);
    pass.dispatchWorkgroups(Math.ceil(count / 64));
    pass.end();
    encoder.copyBufferToBuffer(output, 0, readback, 0, size);
    device.queue.submit([encoder.finish()]);
    await readback.mapAsync(1);
    const mask = new Uint32Array(readback.getMappedRange()).slice();
    readback.unmap();
    return mask;
  } catch {
    // Device loss, a failed pipeline or a blocked adapter all leave the CPU
    // search intact. Its progress event explicitly reports the fallback.
    return null;
  } finally {
    device?.destroy();
  }
}
