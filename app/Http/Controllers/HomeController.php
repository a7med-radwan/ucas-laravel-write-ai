<?php

namespace App\Http\Controllers;

use App\Models\Post;
use App\Models\Tag;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;

class HomeController extends Controller
{
    /**
     * Handle the incoming request.
     */
    public function __invoke(Request $request)
    {
        $tag = $request->query('tag');
        $filtered = is_string($tag) && $tag !== '';
        $loadPosts = fn () => Post::published()
            ->with(['category', 'user'])
            ->when($filtered, fn ($query) => $query->whereHas('tags', function ($query) use ($tag) {
                $query->where('name', $tag)->orWhere('slug', $tag);
            }))
            ->orderByDesc('views')
            ->paginate(3);

        $page = $request->query('page', 1);
        $posts = $filtered
            ? $loadPosts()
            : Cache::remember("home_posts_{$page}", now()->addMinutes(2), $loadPosts);

        $tags = Tag::all();

        $trendingPosts = Post::published()
            ->with(['category', 'user'])
            ->orderByDesc('views')
            ->take(3)
            ->get();

        return view('home', compact('posts', 'tags', 'trendingPosts'));
    }
}
