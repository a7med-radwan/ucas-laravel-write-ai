<?php

namespace App\Http\Controllers\Dashboard;

use App\Actions\FileUpload;
use App\Actions\SyncPostTags;
use App\Http\Controllers\Controller;
use App\Http\Requests\PostRequest;
use App\Models\Category;
use App\Models\Post;
use App\Services\PostService;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Illuminate\Support\Number;
use Illuminate\Support\Str;
use Throwable;

class PostController extends Controller
{

    /**
     * Display a listing of the resource.
     */
    public function index(Request $request)
    {
        $status = $request->query('status', 'published');

        $statuses = ['published', 'draft', 'archived'];
        $counts = Post::query()
            ->whereIn('status', $statuses)
            ->selectRaw('status, COUNT(*) as total')
            ->groupBy('status')
            ->toBase()
            ->pluck('total', 'status');

        $statusOptions = array_map(fn (string $status) => [
            'name' => ucfirst($status),
            'count' => $counts->get($status, 0),
        ], $statuses);

        $user = Auth::user();

        // select * from posts where user_id = ? and status = ? order by created_at desc
        // select * from categories where id in (....)
        $posts = $user->posts()
            ->withTrashed()
            // ->leftJoin('categories', 'posts.category_id', '=', 'categories.id')
            ->with('category') // Eager loading
            ->select([
                'posts.*',
                // 'categories.name as category_name',
            ])
            // ->addSelect(
            //     DB::raw('(SELECT COUNT(*) FROM comments WHERE comments.post_id = posts.id) AS comments_count')
            // )
            ->withCount('comments')
            ->where('status', $status)
            ->orderBy('created_at', 'desc')
            ->paginate(3);

        return view('dashboard.posts.index', [
            'posts' => $posts,
            'status' => $status,
            'status_options' => $statusOptions,
        ]);
    }

    /**
     * Show the form for creating a new resource.
     */
    public function create()
    {
        return view('dashboard.posts.create', [
            'post' => new Post(),
            'categories' => Category::all(),
        ]);
    }

    /**
     * Store a newly created resource in storage.
     */
    public function store(PostRequest $request, PostService $service)
    {
        try {
            $service->create($request);
        } catch (Throwable $e) {
            return back()
                ->withInput()
                ->withErrors([
                    'error' => 'Failed to create post: ' . $e->getMessage(),
                ]);
        }

        // PRG: POST Redirect GET)
        return redirect()
            ->route('dashboard.posts.index')
            ->with('status', 'Post created!');
    }

    /**
     * Display the specified resource.
     */
    public function show(int $id)
    {
        $post = Post::findOrFail($id);

        return view('dashboard.posts.show', [
            'post' => $post,
        ]);
    }

    /**
     * Show the form for editing the specified resource.
     */
    public function edit(int $id)
    {
        $post = Post::findOrFail($id);

        return view('dashboard.posts.edit', [
            'post' => $post,
            'categories' => Category::all(),
        ]);
    }

    /**
     * Update the specified resource in storage.
     */
    public function update(PostRequest $request, FileUpload $fileUpload, SyncPostTags $syncPostTags, string $id)
    {
        $post = Post::findOrFail($id);

        $clean = $request->validated();
        $data = \array_merge($clean, [
            'cover_image' => $fileUpload->handle(key: 'cover', path: 'covers')
        ]);

        $previousCover = $post->cover_image;

        try {
            DB::transaction(function () use ($post, $data, $syncPostTags, $clean) {
                $post->update($data);

                $syncPostTags->handle($post, $clean['tags'] ?? '');
            });
        } catch (Throwable $e) {
            return back()
                ->withInput()
                ->withErrors([
                    'error' => 'Failed to update post: ' . $e->getMessage(),
                ]);
        }

        $prev_cover_image = $previousCover;
        if ($prev_cover_image && $prev_cover_image !== $post->cover_image) {
            Storage::disk('public')->delete($prev_cover_image); // Delete the old cover image from storage
        }

        // PRG: POST Redirect GET
        return redirect()->route('dashboard.posts.index')
            ->with('status', 'Post updated!');
    }

    /**
     * Remove the specified resource from storage.
     */
    public function destroy(string $id)
    {
        //Post::destroy($id);
        $post = Post::findOrFail($id);
        $post->delete();

        // if ($post->cover_image) {
        //     Storage::disk('public')->delete($post->cover_image); // Delete the cover image from storage
        // }

        // PRG: POST Redirect GET
        return redirect()->route('dashboard.posts.index')
            ->with('status', 'Post deleted!');
    }

    public function restore(string $id)
    {
        $post = Post::onlyTrashed()->findOrFail($id);
        $post->restore();

        // PRG: POST Redirect GET
        return redirect()->route('dashboard.posts.index')
            ->with('status', 'Post restored!');
    }

    public function forceDelete(string $id)
    {
        $post = Post::onlyTrashed()->findOrFail($id);

        $post->forceDelete();

        // PRG: POST Redirect GET
        return redirect()->route('dashboard.posts.index')
            ->with('status', 'Post permanently deleted!');
    }
}
