import { Injectable, signal } from '@angular/core';
import { ShortenResponse } from './url.service';

export interface SavedLink extends ShortenResponse {
  originalUrl: string;
  createdAt: string;
}

const STORAGE_KEY = 'short-url.my-links';
const MAX_LINKS = 30;

@Injectable({ providedIn: 'root' })
export class LinkHistoryService {
  readonly links = signal<SavedLink[]>(this.read());

  add(link: SavedLink): void {
    const next = [link, ...this.links().filter(l => l.shortCode !== link.shortCode)].slice(0, MAX_LINKS);
    this.save(next);
  }

  remove(shortCode: string): void {
    this.save(this.links().filter(l => l.shortCode !== shortCode));
  }

  private read(): SavedLink[] {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  private save(links: SavedLink[]): void {
    this.links.set(links);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(links));
    } catch {
    }
  }
}
