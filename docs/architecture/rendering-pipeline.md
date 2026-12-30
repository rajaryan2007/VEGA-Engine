<!-- UHE docs — index: ../README.md · roadmap: ../ROADMAP.md -->

> **Status:** `DONE` — walkthrough of the implemented renderer. Related issues:
> [#12](https://github.com/unhuman-engine/UNHUMAN/issues/12),
> [#30](https://github.com/unhuman-engine/UNHUMAN/issues/30),
> [#32](https://github.com/unhuman-engine/UNHUMAN/issues/32).
> **Code:** `UHE/src/UHE/Renderer3D/`, `UHE/src/UHE/RHI/` and `UHE/src/Platform/Vulkan/`.

# UNHUMAN's Vulkan renderer: from scene to screen

The CPU records commands while the GPU can still be executing the previous frame. That overlap is useful, but it means **finishing a C++ function, finishing a GPU submission and finishing presentation are three different events**. Most synchronization decisions in the engine follow from knowing which event a resource needs to wait for.

The renderer separates three responsibilities:

- **`SceneRenderer`** describes what to draw and which resources each pass reads or writes.
- **The Rendering Hardware Interface (RHI)** gives passes API-independent commands. Its render graph compiler turns resource declarations into an execution order and barriers.
- **The Vulkan backend** allocates resources, records command buffers, submits work to queues and presents an image.

## 1. How are the Vulkan device, queues and swapchain set up?

### From the window to the GPU

1. **Create a Vulkan 1.3 instance.** The instance connects the application to the Vulkan loader and drivers. Development builds can enable validation layers.
2. **Create a window surface.** `glfwCreateWindowSurface` gives Vulkan a presentation target for the GLFW window.
3. **Choose a physical device.** This is an actual GPU exposed by a driver. The engine checks Vulkan version, graphics support, required extensions, bindless descriptor indexing, dynamic rendering, extended dynamic state and push constant capacity. It scores suitable devices, preferring discrete GPUs over integrated and virtual ones.
4. **Create a logical device.** This is the application's interface to the chosen GPU. The backend requests queues and enables features through a device feature chain. It also creates the Vulkan Memory Allocator (VMA) instance.

A **queue family** describes what a set of queues can do. A **queue** is where the application submits work. Having a dedicated queue available does not mean every operation uses it.

| Queue | What the engine does with it |
|---|---|
| Graphics and present | Selects a family that can both draw and present to the window surface. Also handles the synchronous texture upload path. |
| Dedicated compute | Looks for compute without graphics support. Eligible graph passes can run here; otherwise they stay on graphics. |
| Dedicated transfer | Looks for transfer without graphics or compute support. The backend can fall back to graphics when this family is absent. |

### Swapchain configuration

The swapchain owns the images that can be presented. The engine queries the surface capabilities, creates the swapchain, retrieves its images and creates a view for each one. A view tells Vulkan how to interpret the image when using it as an attachment.

| Choice | Policy |
|---|---|
| Format | Prefer `B8G8R8A8_SRGB` with nonlinear sRGB; otherwise use the first available format. |
| Image count | Request at least three, bounded by the surface minimum and maximum. |
| VSync on | FIFO: present in order at display refresh intervals. |
| VSync off | Prefer Mailbox, then Immediate, then FIFO. Immediate can tear. |
| Extent | Use the surface's fixed extent, or clamp the framebuffer dimensions to the supported range. |

On resize, the engine waits for nonzero framebuffer dimensions, waits for the device to become idle and recreates the swapchain, views and per-image presentation semaphores. It also invalidates registrations for the old images. Rendering uses the **swapchain extent**, not a potentially stale window size.

**Source:** [Initialization and recreation](../../UHE/src/Platform/Vulkan/VulkanDevice.cpp), [GPU selection](../../UHE/src/Platform/Vulkan/VulkanPhysicalDevice.cpp), [queue selection](../../UHE/src/Platform/Vulkan/VulkanLogicalDevice.cpp), [swapchain choices](../../UHE/src/Platform/Vulkan/VulkanSwapChain.cpp).

## 2. How do command buffers, synchronization and render passes work?

### Follow one frame

The engine has **two frames in flight**. A frame slot owns reusable recording and synchronization resources. A swapchain image is the actual presentation target. They have different indices and different lifetimes.

For example, the CPU might use frame slot `0` to draw into swapchain image `2`. When it returns to slot `0` two frames later, the presentation system may give it a different image. The engine must not assume `frameIndex == imageIndex`.

```mermaid
sequenceDiagram
    participant CPU
    participant WSI as Swapchain and presentation
    participant GPU as Graphics queue
    CPU->>GPU: Wait for this slot's previous submission
    GPU-->>CPU: Slot fence signaled
    CPU->>WSI: Acquire next image
    WSI-->>CPU: Return image index
    CPU->>CPU: Reclaim resources and record commands
    CPU->>GPU: Submit with imageAvailable wait and slot fence
    CPU->>WSI: Queue present with renderFinished wait
    WSI-->>GPU: imageAvailable permits colour output
    GPU->>GPU: Finish rendering and transition to Present
    GPU-->>WSI: Signal renderFinished for this image
    GPU-->>CPU: Signal slot fence on completion
    WSI->>WSI: Present when ready
```

The diagram shows dependencies, not fixed timing. The image may become available earlier. The CPU can queue presentation **before** rendering finishes because the presentation request includes a semaphore wait.

### Which synchronization primitive solves which problem?

| Mechanism | Question it answers | Use in UNHUMAN |
|---|---|---|
| Fence | Has this GPU submission finished? | The CPU waits before reusing a frame slot's resources. |
| Binary semaphore | Has the operation I depend on signaled readiness? | Acquisition to graphics, and graphics to presentation. |
| Timeline semaphore | Has a queue reached a given progress value? | Frame pacing and compute-to-graphics dependencies. |
| Pipeline barrier | Which earlier accesses must be ordered before which later accesses? | Resource hazards, memory visibility and image layout transitions. |

**Fences.** Each frame slot starts with a signaled fence so its first use does not block. `VulkanDevice::Begin()` waits for the slot's prior work, collects completed readbacks and reclaims resources. The engine resets the fence only immediately before a real submission.

That last detail prevents a deadlock. If acquisition reports an out-of-date swapchain, the engine recreates it and skips the frame. A timeout or `NotReady` also skips the frame, without recreation. No submission means nothing would signal a prematurely reset fence. Leaving it signaled makes the slot safe to revisit.

**Binary semaphores.** Graphics waits on `imageAvailable[frame]` at colour attachment output. This lets unrelated earlier stages proceed without waiting for the swapchain image. Presentation waits on `renderFinished[image]`. The latter belongs to the image because a graphics fence does not prove that presentation has finished consuming its semaphore.

**Timeline semaphores.** Instead of a single signaled state, a timeline has an increasing counter. A consumer can wait for value `7` while a producer later signals `8`. Where supported, the engine uses per-slot timelines for pacing and a separate timeline for compute. The frame fence remains the final CPU reuse check. The backend supports `vkQueueSubmit2` and a legacy submission path.

### How commands are recorded

A **command pool** allocates command buffers. A **command buffer** records instructions such as binding a pipeline, binding geometry and drawing indexed triangles. Recording does not execute those instructions; submitting the work to a queue does.

By default, each graph pass records a **secondary command buffer** from the recording thread's pool. The **primary command buffer** places barriers, opens rendering scopes, executes the secondary buffers in compiled order and closes the scopes. It also records GPU timing and debug labels.

For a graphics pass, the primary's work looks like this in pseudocode:

```text
apply the pass's pre-barriers
beginRendering(attachment views, load/store operations, extent)
executeCommands(pass secondary command buffer)
endRendering()
apply any post-barriers
```

This is Vulkan 1.3 **dynamic rendering**. The graph's graphics passes specify attachments at recording time rather than requiring a prebuilt `VkRenderPass` and `VkFramebuffer` for each combination. Graphics pipelines still need compatible attachment counts and formats.

CPU recording order and GPU execution order are separate concerns. Passes sharing mutable renderer state record serially by default. A pass can opt into concurrent recording through `RecordInParallel()` when its callback is safe. The primary still executes the finished lists in graph order.

### How the graph derives a barrier: shadow mapping

`SceneRenderer::AddPasses` declares the shadow atlas as a depth target. The colour pass later declares a read of that same atlas. These are the essential declarations from the two setup callbacks:

```cpp
// Scene.Shadows
d.Atlas = builder.Write(
    builder.Create("Scene.ShadowAtlas", {state->AtlasSize, state->AtlasSize, TextureFormat::D32_FLOAT}),
    FGWrite::DepthTarget);

// Scene.Color
if (shadowAtlas.IsValid())
    d.Shadow = builder.Read(shadowAtlas);
```

The compiler sees a **read after write**: a fragment shader needs the depth samples that the shadow pass produced. It derives a dependency with these scopes:

| Barrier field | Producer | Consumer |
|---|---|---|
| Pipeline stage | Early and late fragment tests | Fragment shader |
| Memory access | Depth attachment write | Shader read |
| Image use | Depth attachment | Shader-readable texture |

The stage masks identify *when* the operations happen. The access masks identify *which memory accesses* need synchronization. The layout transition makes the image suitable for its next use. A layout change alone is not a substitute for correct stage and access masks.

The graph also handles hazards where the layout stays the same:

- **Write after read:** a pass must not overwrite a texture while an earlier pass is still sampling it.
- **Write after write:** the UI loads and draws over a scene attachment. Both passes use colour attachment layout, but the UI must wait for the scene's writes.
- **Read after read:** two passes sampling the same texture with compatible state and access requirements need no extra barrier between those reads.

### When compute can overlap graphics

A pass can request asynchronous compute. The compiler only grants it when the device has the necessary queue and timeline support, per-pass recording is active, and the resources are suitable. In particular, the compute work must use resources created in the frame, first written by compute and not already used by graphics.

The compute submission waits for the previous frame's graphics work because pooled memory may still be in use. It then signals a compute timeline value. Graphics waits at the consuming stage, or conservatively at all commands if consumers require different stages. The graph emits queue-family release and acquire barriers for resources crossing between families. A semaphore orders submissions; the barriers handle ownership transfer.

**Source:** [Frame loop and async compute](../../UHE/src/Platform/Vulkan/VulkanDevice.cpp), [frame contexts](../../UHE/src/Platform/Vulkan/VulkanFrameContext.cpp), [submission paths](../../UHE/src/Platform/Vulkan/VulkanSemaphore.cpp), [scene passes](../../UHE/src/UHE/Renderer3D/SceneRenderer.cpp), [graph compiler](../../UHE/src/UHE/RHI/RenderGraph/RenderGraphCompiler.cpp), [command recording](../../UHE/src/Platform/Vulkan/RenderGraph/VulkanRenderGraphExecutor.cpp).

## 3. How are GPU memory and resources managed?

VMA handles memory selection, allocation and suballocation for engine-owned Vulkan resources. The engine still decides what each resource is for, how data reaches it and when it can be released.

### Uploads and readback

For a texture upload, the CPU copies pixels into a host-visible **staging buffer**. The GPU needs an image optimized for sampling, so the upload path transitions the destination image to transfer-destination layout, copies the pixels and prepares the mip levels for shader reads.

`ImmediateSubmit()` submits this work on the graphics queue and waits on an upload fence. Only then can the caller destroy the temporary staging buffer. This path is straightforward but blocks the caller; a dedicated transfer queue's presence does not make these uploads asynchronous.

For mapped buffers, `UploadData()` flushes CPU writes through VMA. On readback, the engine waits for the GPU copy to finish and `ReadData()` invalidates the mapped allocation before the CPU reads it. **Waiting for completion and making memory visible are separate requirements.**

### Resource lifetime and deferred destruction

A texture can lose its last C++ owner while a submitted draw still references its image, views, sampler and descriptor slot. Destroying those immediately would invalidate the draw.

The texture destructor moves the owned views and sampler into a deferred callback and captures the allocation and descriptor information. The frame loop drains the deletion queue after the corresponding fence has passed. For exceptional operations such as swapchain recreation, the engine can wait for the device to become idle instead of doing so every frame.

### Temporary textures and aliasing

The graph knows the first and last pass using each temporary resource. **Aliasing** means different images can occupy the same memory when their lifetimes do not overlap and their memory requirements are compatible.

For example, a temporary image used only in passes 1–2 can share a block with one used only in passes 4–5. An image used throughout passes 2–4 overlaps both and needs separate storage. The transient heap keeps a compatible packing across frames and rebuilds it when the requirements change. Resources used on the asynchronous compute queue stay out of this aliasing scheme.

A frame graph handle is valid only for that frame. The swapchain is **imported** because the graph does not own it. A graph-created editor viewport or picking target needed after graph execution is **exported** and fetched again each frame, since a resize can replace it.

### Bindless descriptors

The renderer registers sampled textures in global descriptor arrays. Materials provide indices that shaders use to select their textures. This avoids binding a different texture descriptor set for every draw. It also means a descriptor slot must not be recycled while an older draw can still reference it.

**Source:** [Mapped buffers](../../UHE/src/Platform/Vulkan/VulkanBuffer.cpp), [texture uploads and destruction](../../UHE/src/Platform/Vulkan/VulkanTexture.cpp), [transient heap](../../UHE/src/Platform/Vulkan/RenderGraph/VulkanTransientHeap.h), [descriptor management](../../UHE/src/Platform/Vulkan/VulkanDescriptorManager.cpp).

## 4. Which C++ features keep the renderer safe and maintainable?

The root [CMake configuration](../../CMakeLists.txt) requests C++23. The most important patterns make ownership, borrowing and concurrency explicit.

| C++ feature | Renderer example | Why it matters |
|---|---|---|
| RAII | `vk::raii::Device`, `ImageView`, `Semaphore` and `Fence` | Ties cleanup to an owner, including on early returns. |
| Move semantics | `std::move` transfers texture views into deferred storage. | Keeps the Vulkan objects alive without duplicating ownership. |
| Deleted copy operations | `VulkanTransientHeap` cannot be copied. | Prevents two heaps from claiming the same allocations. |
| Smart pointers | `std::shared_ptr` retains the deferred texture state. | Keeps the captured owner alive until the cleanup callback runs. |
| `std::span` | Passes allocation requests and submission lists without copying. | Expresses a borrowed range; the caller must keep its storage alive. |
| Templates and lambdas | `AddPass<ShadowData>` takes setup and execution callbacks. | Keeps pass-specific data typed and separates resource declarations from drawing. |
| `constexpr` and `std::array` | Fixed frame-slot count and per-slot storage. | Keeps related frame resources sized consistently. |
| `[[nodiscard]]` and typed enums | Allocation results, resource states and pipeline stages. | Makes ignored results and mismatched concepts easier to catch at compile time. |

The key distinction is that **RAII determines who releases a resource; GPU synchronization determines when releasing it is safe**. The deferred texture destructor combines both.

## 5. What was a difficult bug, and how was it solved?

### Main example: a write-after-write race across frames

**Symptom.** Vulkan synchronization validation reported a `WRITE_AFTER_WRITE` hazard when the graph reused an image. Ordinary validation had not identified the race.

**Root cause.** The graph treated the first use of an image in a new frame as though the backing memory had no earlier GPU work. Its first barrier used `TopOfPipe` as the source stage. That did not order the new operation after prior writes. Starting from an `Undefined` image layout lets the application discard old contents; it does **not** cancel work still writing to that memory.

**Fix.** For first use, the compiler now uses `Stage::AllCommands` with `Access::MemoryWrite` to cover prior writes. For later uses it knows the prior stage and access, so it can use those more specific scopes. The compiler also inserts a dependency after writes when the next pass keeps the same attachment layout. Depth synchronization covers both early and late fragment tests so that early loads and clears are included.

**Regression coverage.** The [render graph tests](../../tests/rendergraph/main.cpp) check the first-use source scope, transitions from attachment writes to shader reads, and the barrier between scene and UI writes to the same attachment. On a validation-enabled build, `UHE_SYNC_VALIDATION=1` or `-sync-validation` enables the Vulkan layer's synchronization checks.

**Interview version:**

> I tracked a write-after-write hazard to the render graph's first-use barrier. We were discarding the image's previous contents, but the GPU could still be writing to its memory. I changed the compiler to account for earlier writes and added regression coverage for pooled images and consecutive passes using the same attachment. The lesson was to track resource access history, not just image layouts.

### Two other examples

**Heap corruption during parallel recording.** Shadow cascades and the depth prepass recorded into different command buffers but mutated shared `Renderer3D` state. The fix was to serialize callbacks by default and opt in only passes that are safe to record concurrently. A private command buffer does not make shared C++ state thread-safe.

**Pipeline mismatch between editor and game.** An editor pipeline expected colour plus an integer entity-ID attachment for picking. The game swapchain had only one colour attachment. Binding the editor pipeline in that pass produced 34 validation errors per frame. The fix was to select a pipeline variant matching the target's attachment count and format and compile the swapchain shader with `UHE_NO_ENTITY_ID` so it did not write a second output.
